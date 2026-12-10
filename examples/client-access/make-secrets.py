"""Generate lab-only Kubernetes Secret manifests; pipe directly to kubectl create."""
import base64
import json
import secrets


def encode(value):
    return base64.b64encode(value.encode()).decode()


items = []
for name in ["server", "admin", "reader", "invalid"]:
    user = "reader" if name == "invalid" else name
    password = secrets.token_hex(24)
    data = {"username": encode(user), "password": encode(password)}
    if name == "server":
        health = (
            "client.security.protocol:SASL;client.security.sasl.mechanism:PLAIN;"
            f"client.security.sasl.username:{user};client.security.sasl.password:{password}"
        )
        data["health-auth"] = encode(health)
    else:
        jaas = (
            "FlussClient { org.apache.fluss.security.auth.sasl.plain.PlainLoginModule "
            f'required username="{user}" password="{password}"; }};\n'
        )
        data["jaas.conf"] = encode(jaas)
    items.append({"apiVersion": "v1", "kind": "Secret", "type": "Opaque",
                  "metadata": {"name": f"access-{name}"}, "data": data})
print(json.dumps({"apiVersion": "v1", "kind": "List", "items": items}))
