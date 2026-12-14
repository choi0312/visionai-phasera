# Phasera 실행 가이드

[프로젝트 홈](../README.md) · [실험 설계](experiments.md)

## 코드만 검증하기

Python 3.12, Node.js 22 이상과 pnpm을 사용한다. 아래 테스트는 임시 SQLite와 단색 이미지로 승인·재검사·참조 조회를 검사한다. 신경망 성능은 별도 실험에서 확인한다.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r deployment/requirements.txt httpx2==2.18.1
python -m unittest discover -s tests -v
python experiments/score.py
pnpm install --frozen-lockfile
pnpm typecheck
pnpm build
```

## 실제 이미지와 모델 준비

1. [MVTec AD](https://www.mvtec.com/research-teaching/datasets/mvtec-ad)의 15개 폴더가 있는 디렉터리와 [KoMaP](https://komap.ai/front/competition2026/process1)의 `train.zip`, `valid.zip`을 프로젝트 외부에 준비한다. 예시 경로는 각자 보유한 파일 위치로 바꾼다.
2. Zig 0.13.0의 `zig` 실행 파일과 PyTorch를 준비한다. 학습은 Apple Silicon에서 MPS를 우선 사용하며 CPU에서도 실행할 수 있다.

```bash
python -m pip install torch
python tools/prepare_assets.py --train /data/train.zip --mvtec /data/mvtec
python tools/train_unet.py /data/train.zip
./tools/build_wasm.sh
python experiments/validate_unet.py /data/valid.zip
```

[특징 생성 코드](../tools/prepare_assets.py)는 학습 이미지 70장과 [개발용 외관 사진 200장](../tools/products.txt)으로 품목 식별에 쓰는 특징을 만든다. 모델은 파일명과 결함 라벨을 입력받지 않는다. 품목별 정상 사진 두 장씩은 별도로 준비한다. [학습 코드](../tools/train_unet.py)는 경량 U-Net의 가중치를 내보내고 [C 구현](../tools/unet.c)은 WebAssembly로 컴파일된다. 웹 서버에서는 Wasmtime으로 실행한다.

## 로컬 실행

Apple Silicon에서 외관 검사까지 사용하려면 같은 가상환경에서 다음을 실행한다. 로컬 모델은 MLX용 Qwen3-VL-4B 4비트다. 이 단계를 건너뛰면 로컬에서 합금 검사만 가능하다.

```bash
python -m pip install -r server/requirements.lock
python server/model_download.py
```

```bash
python -m uvicorn app:app --app-dir server --host 127.0.0.1 --port 8781
```

[로컬 앱](http://127.0.0.1:8781)을 연다. 프론트엔드 개발 시 다른 터미널에서 `pnpm dev`를 실행하고 [개발 화면](http://127.0.0.1:5187)을 사용한다. 최초 실행 시 검사 기준과 참조 사진을 DB에 적재한다. 공개 버전의 승인 목록은 비어 있다.

## AWS와 RunPod 연결

- **AWS Lightsail**에서 [systemd 서비스](../deployment/phasera.service)는 내부 포트 8781로 FastAPI를 실행한다. 앱은 `/srv/phasera`, 가상환경은 `/opt/phasera`, DB는 `/var/lib/phasera`에 둔다. 서비스 사용자 `phasera`가 DB 경로에 쓸 수 있어야 한다.
- **Nginx**는 [설정 예시](../deployment/nginx.conf)의 `_PUBLIC_IP_`를 서버 도메인 또는 IP로 교체하고 해당 인증서를 연결한다. HTTPS로 빌드한 화면을 제공하고 API를 프록시한다. 진행 단계가 바로 전달되도록 응답 버퍼링을 끈다.
- **RunPod Serverless**는 Qwen/Qwen3-VL-8B-Instruct를 OpenAI 호환 vLLM 엔드포인트에 올린다. 요청당 이미지 3장 이상, 스트리밍을 지원해야 한다. 원본의 축소본 한 장, 정상 사진 두 장과 기준 문구가 외부 GPU로 전송된다. 전송 권한이 있는 자료만 사용한다.
- **환경 설정**은 서버 전용 `/etc/phasera.env`에 `PHASERA_ENDPOINT`(엔드포인트 ID), `RUNPOD_API_KEY`(호출용 키), `PHASERA_AUTH_HASH`(강한 임의 접속 암호의 SHA-256 16진수)를 지정한다. 서비스 파일에 `PHASERA_BACKEND=runpod`가 지정돼 있다. 클라이언트에 키를 전달하지 않는다. 운영 도입 시 개인별 계정과 접근 제어를 별도로 마련한다.

## 동작 확인

- **외관 모델 준비**는 사진 없이 GPU를 미리 깨운다. 유휴 상태에서 처음 호출하면 모델 로딩에 시간이 걸리며 GPU 사용료가 발생한다.
- **모델 선택**은 합금까지의 거리가 등록 임곗값 이내이고 외관까지의 거리의 85% 미만이면 U-Net을 고른다. 나머지는 외관 사진 중 가까운 세 장으로 품목을 투표한다. 신뢰하기 어려운 경우 품목을 직접 지정한다. 모델의 학습 데이터 포함 여부는 이 거리로 확인할 수 없다.
- **외관 검사**는 품목으로 내부 기준을 조회하고 정상 사진을 시각 특징 거리순으로 정렬한다. 현재 품목당 두 장을 보유해 두 장 모두를 사용한다.
- **진행 화면**은 모델 선택을 5.6초 표시한다. 이후 합금 1.55초, 외관 4.25초 이상을 확보한다. 실제 처리 시간은 이 구간에 포함된다. API는 `show_path=true`일 때만 표시 대기를 적용한다. 화면에 표시하는 총 경과 시간에는 이 대기가 포함된다.
- **승인과 재검사**는 서로 다른 검사 ID로 구분한다. 같은 이미지를 다시 올리거나 승인 알림·상세 화면에서 **같은 이미지로 새 검사**를 누르면 원본으로 처음부터 분석한다. 동일 ID의 승인 재전송은 기존 기록을 반환한다. 미승인 결과는 두 시간이 지난 뒤 다음 저장 또는 서버 재시작 때 정리한다.
