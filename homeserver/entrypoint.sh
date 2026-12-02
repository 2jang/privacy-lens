#!/bin/sh
# 컨테이너에서 Privacy Lens 를 띄운다(Dockerfile 의 CMD).
# 켠 직후에는 첫 분석이 오래 걸리므로, 엔진이 준비되면 샘플 사진(run.py 가 samples/out 에 만든다)으로 한 번 미리 돌린다.
# 판단 설정은 .env 의 PL_JUDGE_PROVIDER=rules 를 따르므로 외부 AI 는 부르지 않는다.
cd /app
(
  port="${PORT:-8101}"
  for _ in $(seq 1 180); do
    curl -s -m 5 "http://127.0.0.1:$port/health" | grep -q '"engine_ready": *true' && break
    sleep 2
  done
  img="$(ls samples/out/*_flat.png 2>/dev/null | head -1)"
  [ -n "$img" ] && curl -s -o /dev/null -m 900 -F "image=@$img" "http://127.0.0.1:$port/analyze"
) >/dev/null 2>&1 &
exec python run.py
