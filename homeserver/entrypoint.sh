#!/bin/sh
# 컨테이너에서 Privacy Lens 를 띄운다(Dockerfile 의 CMD).
# 켠 직후에는 첫 분석이 오래 걸리므로, 엔진이 준비되면 샘플 사진(run.py 가 samples/out 에 만든다)으로 한 번 미리 돌린다.
# 판단 설정은 .env 의 PL_JUDGE_PROVIDER=rules 를 따르므로 외부 AI 는 부르지 않는다.
cd /app
warm_up() {
  port="${PORT:-8101}"
  for _ in $(seq 1 180); do
    curl -s -m 5 "http://127.0.0.1:$port/health" | grep -q '"engine_ready": *true' && break
    sleep 2
  done
  img="$(ls samples/out/*_flat.png 2>/dev/null | head -1)"
  [ -n "$img" ] && curl -s -o /dev/null -m 900 -F "image=@$img" "http://127.0.0.1:$port/analyze"
}
# 괄호로 한 번 더 감싸 예열을 이 셸에서 떼어 놓는다. 그러면 예열이 끝났을 때 docker-init(compose 의 init: true)이 거둔다.
# `warm_up &` 로만 두면 exec 뒤에 부모가 python 이 되는데, python 은 모르는 자식을 거두지 않아 좀비(<defunct>)가 남는다.
( warm_up >/dev/null 2>&1 & )
exec python run.py
