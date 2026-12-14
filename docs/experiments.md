# 두 검사 과제를 설계한 방법

[프로젝트 홈](../README.md) · [프롬프트](../experiments/prompts.json) · [모델 설정](../experiments/model.json) · [개별 결과](../experiments/results.csv)

## 비교 조건

동일한 Qwen3-VL-8B-Instruct 가중치를 고정하고 각 사진에 세 입력을 적용했다. M0는 사진과 기본 질문, M1은 M0에 품목별 기준을 더한 조건이다. M2는 M1에 정상 또는 통과 사진 두 장과 비교 지시를 추가했다. 사진에 따라 두 참조의 순서를 교대했다.

- **제품 외관** · MVTec AD 15개 품목의 개발용 200장에서 품목별 검사 문구를 골랐다. 후보 3개의 판정 정확도와 설명 일치율을 동일 비중으로 평균한 뒤 품목 점수 ⅔와 전체 점수 ⅓을 반영했다. 조건을 고정한 뒤 경로가 겹치지 않는 200장으로 평가했다. 정상·이상 각 100장이며 정상 예시는 같은 품목의 `train/good`에서 골랐다.
- **금속 미세조직** · KoMaP 검증 20장의 정답 마스크에서 공정 Si의 픽셀 수가 초정 Si보다 큰 7장을 재검 대상으로 정했다. M2에는 학습셋의 통과 사진 2장을 사용했다. 이 규칙은 프로젝트에서 정한 비교 기준이다.
- **경량 U-Net** · 70장으로 4개 클래스를 학습했다. 512×368 흑백 입력, 128×128 패치, 배치 10, AdamW, 1,250스텝, 시드 14를 사용했다. 손실은 교차 엔트로피 46%와 Dice 손실 54%의 가중합이다. 모델의 마스크에 같은 재검 규칙을 적용했다. 19/20은 재검 여부가 일치한 사진 수이며 분할 IoU와는 단위가 다르다.

## 결과를 읽는 법

판정 정확도는 전체 사진 중 판정이 정답과 일치한 비율이다. 설명 일치율은 MMAD 설명 문항이 있는 이상 사진 97장에서 계산했다. 모델은 보기를 보지 않고 근거를 먼저 작성했다. BGE-M3로 근거와 보기 4개를 임베딩한 뒤 정답과의 코사인 유사도가 세 오답 모두보다 높은 경우만 일치로 셌다. 설명의 의미 유사도를 측정하며 추론 과정 전체의 타당성을 보장하지 않는다.

| 조건 | 정답 / 전체 | 미탐 | 오탐 | 재검 후보 | 설명 일치 |
|---|---:|---:|---:|---:|---:|
| M0 | 156/200 | 42 | 2 | 60 | 40/97 |
| M1 | 159/200 | 40 | 1 | 61 | 49/97 |
| M2 | 164/200 | 13 | 23 | 110 | 58/97 |

위 표는 제품 외관에 대한 오프라인 실험이다. 온라인 앱은 한국어 응답과 불확실 시 재검 선택지를 제공하며 입력 해상도와 지시문도 다르다. 실제 웹 서비스에 표의 정확도를 그대로 적용할 수 없다.

## 검증과 재사용

- [score.py](../experiments/score.py)는 익명화한 사진별 정답, 예측, 정답 유사도와 최고 오답 유사도를 집계한다. Qwen 660건과 경량 U-Net 20건을 포함한다.
- [compare.py](../experiments/compare.py)는 원래 입력 문구를 재구성한다. GPU에서 한 사례를 다시 추론하려면 별도 환경에서 vLLM 0.16.0, Transformers 4.57.6과 Pillow를 준비하고 `python experiments/compare.py bottle target.png normal1.png normal2.png`를 실행한다. 금속은 `alloy`와 통과 사례 두 장을 사용한다. 원 실험은 BF16, 온도 0, 외관 896×896, 합금 896×640으로 실행했다.
- [validate_unet.py](../experiments/validate_unet.py)는 제공받은 `valid.zip`에서 정답 픽셀을 집계하고 서버의 분할 모델로 재검 규칙을 검증한다.

## 데이터와 도구

- [MVTec AD](https://www.mvtec.com/research-teaching/datasets/mvtec-ad) · Bergmann 외, CVPR 2019. 데이터 배포 조건은 [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/)이다. 사업 적용 전 사용 권한을 별도로 확인해야 한다.
- [KoMaP 경진대회](https://komap.ai/front/competition2026/process1) · 합금 사진과 마스크는 대회 제공 절차를 따른다. [Al-Si-Ni 연구](https://doi.org/10.1016/j.jallcom.2024.176580)는 미세조직 해석의 배경이다.
- [MMAD](https://huggingface.co/datasets/jiang-cc/MMAD) · [Qwen3-VL-8B-Instruct](https://huggingface.co/Qwen/Qwen3-VL-8B-Instruct) · [BGE-M3](https://huggingface.co/BAAI/bge-m3) · [로컬 MLX 모델](https://huggingface.co/mlx-community/Qwen3-VL-4B-Instruct-4bit)
- 화면 구성은 Figma Make 커뮤니티의 *Medical Imaging Dashboard v.28.01*을 참고했다. 아이콘은 [Lucide](https://lucide.dev/)를 사용했다.
