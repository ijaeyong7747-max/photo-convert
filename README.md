# 사진 변환

휴대폰 화면에서 사진을 올리면 gcube GPU 서버의 ComfyUI 워크플로로 변환한다. 디스코드 DM "링크 열어" / "종료해" 로 켜고 끈다.

- web/ : 화면(app.html)과 서버(server.py). server.py 안에 모델 10개의 주소와 크기, 노드 9개의 버전이 적혀 있어 켤 때 자동으로 받는다.
- control/ : 디스코드 봇과 gcube 설정. 켜는 순서는 control/켜는법.md
- 원본/ : 변환 전 사진. 워크플로 원본은 https://github.com/cebeuq/Synthid-Bypass 의 Synthid-Bypass-v2.0.json 이고, 실제로 쓰는 설정은 web/prompt.json
- 비교/ : 확대 비교 사진

접속 키와 토큰은 이 저장소에 없다.
