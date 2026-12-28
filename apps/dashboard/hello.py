# apps/dashboard/hello.py — 3교시: 파이썬 파일 하나가 화면이 되는 순간
import streamlit as st  # 화면(웹페이지)을 파이썬으로 그리는 도구

# ① 실행 횟수 세기 — session_state 는 '이 브라우저 탭'이 기억하는 상자(재실행해도 남음)
if "runs" not in st.session_state:
    st.session_state["runs"] = 0
st.session_state["runs"] += 1          # 파일이 위에서 아래로 한 번 돌 때마다 +1

# ② 화면에 쓰기 — 위에서 아래 순서 그대로 화면에 쌓인다
st.title("영등포구 보건소 · 첫 화면")
gu = st.selectbox("구를 고르세요", ["영등포구", "강북구", "서초구"])  # 바꾸면 파일 전체가 다시 실행
st.write(f"고른 구: **{gu}**")
st.button("다시 그리기")               # 눌러도 파일 전체가 다시 실행
st.caption(f"이 파일이 실행된 횟수: {st.session_state['runs']}번")
print(f"[hello] 실행 {st.session_state['runs']}번째 · 고른 구 = {gu}", flush=True)  # 서버 터미널에 찍힘
