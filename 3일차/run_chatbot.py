"""Streamlit 실행 래퍼 — Windows SSL 인증서 저장소 오류 우회."""
import ssl
import sys
from pathlib import Path

# Windows에서 손상된 인증서로 [ASN1: NOT_ENOUGH_DATA] 오류가 날 때 우회
ssl.SSLContext._load_windows_store_certs = lambda self, storename, purpose: None

from streamlit.web import cli as stcli

APP_PATH = Path(__file__).resolve().parent / "chatbot_app.py"


def main():
    sys.argv = ["streamlit", "run", str(APP_PATH), *sys.argv[1:]]
    sys.exit(stcli.main())


if __name__ == "__main__":
    main()
