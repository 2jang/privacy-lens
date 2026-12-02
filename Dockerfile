# 홈서버(CPU 전용, GPU 없음)에서 Privacy Lens 를 실행하는 이미지. 실행은 compose.homeserver.yml.
# 모델은 이미지에 넣지 않는다. 서버에 있는 모델 폴더를 실행할 때 연결한다.
FROM python:3.12-slim-trixie

# fonts-nanum: 시작 점검(run.py)과 샘플 생성에 한글 글꼴이 필요하다. samples/fonts.py 가 나눔고딕을 찾는다.
# libgomp1: Paddle·onnxruntime 의 OpenMP. curl: 예열과 상태 확인.
RUN apt-get update \
 && apt-get install -y --no-install-recommends fonts-nanum libgomp1 curl \
 && rm -rf /var/lib/apt/lists/*

# 패키지는 홈서버에서 잘 돌던 가상환경과 같은 판으로 맞춘다(homeserver/requirements.lock, 의존성까지 고정).
# - torch·torchvision: 같은 판의 CPU 빌드(GPU 판은 CUDA 라이브러리만 5GB 가 넘는다)
# - paddlepaddle: 공식 CPU 인덱스의 3.2.2. 3.3.x 는 CPU(oneDNN) 추론에서 NotImplementedError 로 죽는다(requirements.txt 참고).
# - OpenCV: 가상환경처럼 세 가지를 모두 둔다. PaddleX 는 opencv-contrib-python==4.10.0.84 가 설치돼 있는지
#   설치 기록으로 확인하고, 없으면 OCR 파이프라인을 만들지 않는다. 실제 cv2 파일은 마지막에 설치하는
#   opencv-python-headless 5.0.0 이 쓰이게 한다(가상환경에서 쓰이던 판, 화면 라이브러리가 필요 없다).
COPY homeserver/requirements.lock /tmp/requirements.lock
RUN --mount=type=cache,id=privacy-lens-pip,target=/root/.cache/pip \
    pip install --upgrade pip \
 && pip install --no-deps torch==2.14.1 torchvision==0.29.1 --index-url https://download.pytorch.org/whl/cpu \
 && pip install --no-deps paddlepaddle==3.2.2 -i https://www.paddlepaddle.org.cn/packages/stable/cpu/ \
 && pip install --no-deps opencv-contrib-python==4.10.0.84 opencv-python==5.0.0.93 \
 && pip install --no-deps --force-reinstall opencv-python-headless==5.0.0.93 \
 && pip install --no-deps -r /tmp/requirements.lock \
 && python -c "import cv2; assert cv2.__version__.startswith('5.0.0'), cv2.__version__" \
 && python -c "from paddlex.utils.deps import is_extra_available as ok; assert ok('ocr-core'), 'PaddleX OCR 의존성 부족'"

# 홈서버 계정(minipc, 1000:1000)과 같은 번호로 실행해야 연결한 모델 폴더를 읽고 쓸 수 있다.
RUN useradd --uid 1000 --create-home app
WORKDIR /app
COPY --chown=app:app . /app
USER app

# PaddleOCR 모델 위치(연결한 폴더). 모델이 이미 있으므로 시작할 때 모델 저장소 연결 확인을 건너뛴다.
ENV PYTHONUNBUFFERED=1 \
    PADDLE_PDX_CACHE_HOME=/models/paddlex \
    PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK=True
EXPOSE 8101
CMD ["sh", "homeserver/entrypoint.sh"]
