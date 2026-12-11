# Apache Fluss on Kubernetes — hands-on labs

[한국어](README.md) · [Local kind setup](docs/kind.md) · [Selected run records](test-results/reader/README.md)

The Korean and English editions share the same manifests, Helm values, SQL and scripts. The command below downloads the current labs. For an exact match with the book, use the tag printed in your edition. The [Korean edition labs](https://github.com/swoogi/fluss-operation-book/tree/labs-2026-12-11-r3) are available by tag. Chapter walkthroughs in this release are written in Korean. The paths and commands are shared across languages.

```bash
git clone --depth 1 \
  https://github.com/swoogi/fluss-operation-book.git
cd fluss-operation-book
```

Run commands in Bash from the repository root. The labs use Fluss and its Helm chart 1.0.0, Flink 2.3.0 and Java 17 for the SQL client. For a laptop, use Docker on Colima or inside WSL 2 Ubuntu with Buildx, kind, kubectl, Helm 3 and Python 3.9+. Chapter 8 also uses javac 17 or newer on the host. Chapters 10, 12 and 13 create dedicated clusters as part of their own instructions.

| Chapter | Lab |
|---|---|
| 1 | [Install Fluss and run the first SQL write and read](examples/first-deployment/README.md) |
| 2 | [Size a PVC and check data after replacing a Pod](examples/tablet-pvc/README.md) |
| 3 | [Configure RustFS for remote logs](examples/rustfs/README.md) |
| 4 | [Inspect server and replica placement across workers](examples/worker-placement/README.md) |
| 5 | [Test client connectivity, authentication and permissions](examples/client-access/README.md) |
| 6 | [Record metrics before and after writing events](examples/steady-state/README.md) |
| 7 | [Change configuration and check when it takes effect](examples/config-change/README.md) |
| 8 | [Add a TabletServer, rebalance and measure reads and writes](examples/scale-rebalance/README.md) |
| 9 | [Replace TabletServers one at a time](examples/rolling-maintenance/README.md) |
| 10 | [Stop a worker and check recovery](examples/worker-outage/README.md) |
| 11 | [Diagnose remote storage access and restore reads](examples/remote-diagnosis/README.md) |
| 12 | [Recover from loss of a TabletServer volume](examples/volume-recovery/README.md) |
| 13 | [Measure disk pressure and expand a filesystem](examples/capacity-pressure/README.md) |
| 14 | Inspect [replica volumes](examples/volume-recovery/inspect-replica-volume.sh) and use the [selected run records](test-results/reader/README.md) to assess a production deployment. |

See the [measurements and outcomes cited in the book](test-results/reader/README.md) for this revision. Intel WSL 2 runs cover [DNS and permissions in chapter 5](test-results/reader/ch05.md#wsl-2에서-확인한-dns와-접근-권한) and [scaling and warm-up failure in chapter 8](test-results/reader/ch08.md#wsl-2에서-확인한-증설과-예열-실패). Earlier runs cover SQL image loading in chapters 6 and 7 and the outage and recovery sequence in chapter 11. See the [verification record](test-results/reader/ch11.md#intel-wsl-2에서-관찰한-결과). Save the logs and measurements you need before running each lab’s cleanup commands.
