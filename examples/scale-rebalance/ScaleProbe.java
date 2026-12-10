import org.apache.fluss.client.Connection;
import org.apache.fluss.client.ConnectionFactory;
import org.apache.fluss.client.table.Table;
import org.apache.fluss.client.table.scanner.ScanRecord;
import org.apache.fluss.client.table.scanner.log.LogScanner;
import org.apache.fluss.client.table.scanner.log.ScanRecords;
import org.apache.fluss.client.table.writer.AppendWriter;
import org.apache.fluss.config.ConfigOptions;
import org.apache.fluss.config.Configuration;
import org.apache.fluss.metadata.TableBucket;
import org.apache.fluss.metadata.TablePath;
import org.apache.fluss.row.BinaryString;
import org.apache.fluss.row.GenericRow;

import java.io.BufferedWriter;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.time.Duration;
import java.util.Locale;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.TimeoutException;
import java.util.concurrent.atomic.AtomicBoolean;

/** One writer and one independent six-bucket reader on the existing chapter 8 table. */
public class ScaleProbe {
    private static final TablePath TABLE = TablePath.of("ops", "scale_events");
    private static final int FIRST_ID = 810000;

    private static synchronized void log(BufferedWriter ledger, String op, String status, long start, long end,
            long nanos, int id, int bucket, long offset, String detail) throws IOException {
        ledger.write(String.format(Locale.ROOT, "%s\t%s\t%d\t%d\t%.3f\t%d\t%d\t%d\t%s%n",
                op, status, start, end, nanos / 1_000_000.0, id, bucket, offset,
                detail.replaceAll("[\\r\\n\\t]+", " ")));
        ledger.flush();
    }

    private static void write(Table table, Path stop, BufferedWriter ledger) throws Exception {
        AppendWriter writer = table.newAppend().createWriter();
        for (int id = FIRST_ID; !Files.exists(stop); id++) {
            String note = "probe-" + id;
            GenericRow row = new GenericRow(2);
            row.setField(0, id);
            row.setField(1, BinaryString.fromString(note));
            long start = System.currentTimeMillis();
            long tick = System.nanoTime();
            String status = "ok";
            try {
                writer.append(row).get(5, TimeUnit.SECONDS);
            } catch (Exception failure) {
                status = failure instanceof TimeoutException ? "timeout" : "error";
                note = failure.toString();
            }
            log(ledger, "write", status, start, System.currentTimeMillis(),
                    System.nanoTime() - tick, id, -1, -1, note);
            // Each attempt has a new ID, including the attempt after a timeout.
            Thread.sleep(100);
        }
    }

    private static void read(LogScanner scanner, AtomicBoolean finished, BufferedWriter ledger) throws Exception {
        for (int bucket = 0; bucket < 6; bucket++) {
            scanner.subscribeFromBeginning(bucket);
        }
        long drainUntil = Long.MAX_VALUE;
        while (System.nanoTime() < drainUntil) {
            if (finished.get() && drainUntil == Long.MAX_VALUE) {
                drainUntil = System.nanoTime() + Duration.ofSeconds(3).toNanos();
            }
            long start = System.currentTimeMillis();
            long tick = System.nanoTime();
            ScanRecords result;
            try {
                result = scanner.poll(Duration.ofMillis(100));
            } catch (Exception failure) {
                log(ledger, "poll", "error", start, System.currentTimeMillis(), System.nanoTime() - tick,
                        -1, -1, -1, failure.toString());
                Thread.sleep(100);
                continue;
            }
            long end = System.currentTimeMillis();
            long elapsed = System.nanoTime() - tick;
            log(ledger, "poll", result.isEmpty() ? "empty" : "ok", start, end, elapsed,
                    -1, -1, -1, Integer.toString(result.count()));
            for (TableBucket bucket : result.buckets()) {
                for (ScanRecord record : result.records(bucket)) {
                    log(ledger, "row", "ok", start, end, elapsed, record.getRow().getInt(0),
                            bucket.getBucket(), record.logOffset(), record.getRow().getString(1).toString());
                }
            }
        }
    }

    public static void main(String[] args) throws Exception {
        Path stop = Path.of(args[0]);
        Configuration config = new Configuration();
        config.setString("bootstrap.servers", "coordinator-server-hs:9124");
        config.set(ConfigOptions.CLIENT_WRITER_ACKS, "all");
        config.set(ConfigOptions.CLIENT_WRITER_BUCKET_NO_KEY_ASSIGNER,
                ConfigOptions.NoKeyAssigner.ROUND_ROBIN);
        AtomicBoolean finished = new AtomicBoolean();
        try (BufferedWriter ledger = Files.newBufferedWriter(stop.resolveSibling("events.tsv"),
                    StandardOpenOption.CREATE_NEW, StandardOpenOption.WRITE);
                Connection connection = ConnectionFactory.createConnection(config);
                Table readerTable = connection.getTable(TABLE);
                Table writerTable = connection.getTable(TABLE);
                LogScanner scanner = readerTable.newScan().createLogScanner()) {
            ledger.write("op\tstatus\tstart_ms\tend_ms\telapsed_ms\tid\tbucket\toffset\tdetail\n");
            ledger.flush();
            java.util.concurrent.FutureTask<Void> reads = new java.util.concurrent.FutureTask<>(() -> {
                read(scanner, finished, ledger);
                return null;
            });
            Thread reader = new Thread(reads, "scale-reader");
            reader.start();
            try {
                write(writerTable, stop, ledger);
            } finally {
                finished.set(true);
            }
            reads.get(10, TimeUnit.SECONDS);
        }
    }
}
