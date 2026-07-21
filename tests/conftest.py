import sys
from pathlib import Path

# 패키지 루트('VTMAK dataset')를 import 경로에 넣는다. 경로에 공백이 있어
# 일반적인 설치 방식 대신 sys.path 주입을 쓴다.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
