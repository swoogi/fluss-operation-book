# Shared by the chapter scripts. The caller supplies out.
base=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
ns=fluss-config
ctx=$(cat "$out/kube-context")
uid=$(cat "$out/namespace-uid")
k=(kubectl --context "$ctx" -n "$ns" --request-timeout=20s)
current_uid=$("${k[@]}" get ns "$ns" -o jsonpath='{.metadata.uid}')
if [[ -z $uid || $uid != "$current_uid" ]]; then
  echo "실행 기록과 $ns 네임스페이스의 UID가 다릅니다." >&2
  exit 1
fi
