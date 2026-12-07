# -*- coding: utf-8 -*-
import streamlit as st
import pandas as pd
import plotly.graph_objects as go
from datetime import datetime, timedelta, date
from zoneinfo import ZoneInfo
import base64
import re

def now_kst():
    return datetime.now(ZoneInfo("Asia/Seoul")).replace(tzinfo=None)

st.set_page_config(page_title="RPA DashBorad", layout="wide")

def get_base64_image(image_path):
    try:
        with open(image_path, "rb") as img_file:
            return base64.b64encode(img_file.read()).decode()
    except: return ""

logo_base64 = get_base64_image("logo.png")

st.markdown(f"""
    <style>
    div[data-testid="stAppViewBlockContainer"] {{
        max-width: 1500px !important;
        margin: 0 auto !important;
        padding-top: 1.5rem !important;
    }}
    [data-testid="stMetricValue"] {{ font-size: 26px !important; font-weight: 800 !important; line-height: 1.2 !important; color: #1E2732; }}
    [data-testid="stMetricLabel"] {{ font-size: 14px !important; margin-bottom: 2px !important; color: #555; }}
    .header-wrapper {{ display: flex; align-items: center; gap: 20px; }}
    hr {{ margin: 15px 0 !important; opacity: 0.5; }}
    .agg-table {{ width: 100%; border-collapse: collapse; margin-bottom: 20px; table-layout: fixed; }}
    .agg-table th, .agg-table td {{ text-align: center !important; border: 1px solid #dee2e6; padding: 10px !important; font-size: 14px !important; }}
    .agg-table th {{ background-color: #f8f9fa; font-weight: bold; color: #444; }}
    .left-text {{ text-align: left !important; padding-left: 15px !important; }}
    .error-red {{ color: #d32f2f; font-weight: 600; text-align: left !important; font-size: 14px; }}
    </style>
    """, unsafe_allow_html=True)

if 'logged_in' not in st.session_state:
    st.session_state.logged_in = False
if 'user_id' not in st.session_state:
    st.session_state.user_id = ""

def get_allowed_users():
    try:
        return dict(st.secrets["passwords"])
    except Exception:
        return {}   

def login():
    ALLOWED_USERS = get_allowed_users()
    st.markdown("""
        <style>
        div[data-testid="stAppViewBlockContainer"] { padding-top: 8rem !important; }
        .login-box-with-logo, .header-wrapper, .agg-table { display: none !important; }
        .login-wrapper { max-width: 400px; margin: 0 auto; text-align: center; }
        [data-testid="stVerticalBlock"] { background-color: transparent !important; }
        </style>
    """, unsafe_allow_html=True)

    _, center_col, _ = st.columns([1, 2, 1])
    with center_col:
        st.markdown("<div class='login-wrapper'>", unsafe_allow_html=True)
        st.markdown("""
            <div style="margin-bottom: 40px;">
                <h1 style="color: #1E2732; font-size: 36px; font-weight: 900; letter-spacing: -1px; margin-bottom:0;">
                    RPA <span style="color: #4A90E2;">DASHBOARD</span>
                </h1>
                <p style="color: #888; font-size: 14px; font-weight: 700; text-transform: uppercase; margin-top:0;">
                    Real-time Process Monitoring
                </p>
            </div>
        """, unsafe_allow_html=True)

        user_input = st.text_input("아이디", placeholder="ID를 입력하세요", key="login_id")
        pass_input = st.text_input("비밀번호", type="password", placeholder="Password를 입력하세요", key="login_pw")

        if st.button("로그인", width="stretch"):
            if user_input in ALLOWED_USERS and ALLOWED_USERS[user_input] == pass_input:
                st.session_state.logged_in = True
                st.session_state.user_id = user_input
                st.rerun()
            else:
                st.error("아이디 또는 비밀번호가 일치하지 않습니다.")
        st.markdown("</div>", unsafe_allow_html=True)

if not st.session_state.logged_in:
    login()
    st.stop()

@st.cache_data(ttl=60)
def load_rpa_log_from_nas(start_date, end_date):
    import requests, io
    cfg = st.secrets["nas"]
    r = requests.get(cfg["url"], auth=(cfg["user"], cfg["password"]), timeout=15)
    r.raise_for_status()

    # 표준 11칸 규격: 날짜,수행시간,RPA명,실행주기,주관부서,상태,재기동,구동시간(초),에러내용,수신인,참조인
    STD = ["날짜", "수행시간", "RPA명", "실행주기", "주관부서",
           "상태", "재기동", "구동시간(초)", "에러내용", "수신인", "참조인"]
    # index_col=False: 로그 원본에서 열(예: 참조인)을 지워 헤더와 데이터 칸 수가
    #   어긋나도 열이 한 칸씩 밀리지 않게 함(여분 칸은 버림). 과거 ValueError 방지.
    df = pd.read_csv(io.StringIO(r.content.decode("utf-8-sig")),
                     dtype=str, keep_default_na=False,
                     index_col=False, on_bad_lines="skip")
    # 표준 스키마로 정규화: 없는 열은 빈값으로 추가 → 표준 순서로 고정(여분 열 버림)
    for _c in STD:
        if _c not in df.columns:
            df[_c] = ""
    df = df[STD].copy()

    df = df.rename(columns={'구동시간(초)': '구동시간'})
    df['상태'] = df['상태'].astype(str).str.strip().replace(
        {'실패': '오류', 'FAIL': '오류', 'Fail': '오류', 'fail': '오류',
         'ERROR': '오류', 'Error': '오류', 'error': '오류',
         'SUCCESS': '성공', 'Success': '성공', 'success': '성공'})
    # 날짜: 깨진 값은 NaT 처리 후 해당 행 제거(한 줄 깨져도 전체가 안 죽게)
    df['날짜'] = pd.to_datetime(df['날짜'], errors='coerce').dt.date
    df = df[df['날짜'].notna()].copy()
    df = df[(df['날짜'] >= start_date) & (df['날짜'] <= end_date)].copy()
    def _fmt_time(t):
        t = str(t).strip()
        if ':' in t:
            hh, mm = t.split(':')[0], t.split(':')[1][:2]
            try:
                return f"{int(hh):02d}:{mm.zfill(2)}"
            except ValueError:
                return t
        return t
    df['수행시간'] = df['수행시간'].apply(_fmt_time)
    # hour: 숫자가 아니면 0 (밀린 데이터가 들어와도 int() 오류 안 나게)
    df['hour'] = pd.to_numeric(df['수행시간'].str.slice(0, 2), errors='coerce').fillna(0).astype(int)
    df['날짜_표시'] = pd.to_datetime(df['날짜'].astype(str)).dt.strftime('%m월 %d일')
    df['에러내용'] = df['에러내용'].replace('', '-').fillna('-')
    df['수신인'] = df['수신인'].fillna('')
    df['참조인'] = df['참조인'].fillna('')
    df['재기동'] = df['재기동'].fillna('')
    df['구동시간'] = pd.to_numeric(df['구동시간'], errors='coerce').fillna(0).astype(int)
    return df.sort_values(['날짜', '수행시간']).reset_index(drop=True)

# 업무 마스터 로드 (NAS의 업무마스터.csv) — 전체 RPA 리스트 + 주기
@st.cache_data(ttl=300)
def load_master_from_nas(name="업무마스터.csv"):
    import requests, io
    from urllib.parse import quote
    cfg = st.secrets["nas"]
    master_url = cfg["url"].rsplit("/", 1)[0] + "/" + quote(name)
    r = requests.get(master_url, auth=(cfg["user"], cfg["password"]), timeout=15)
    r.raise_for_status()
    m = pd.read_csv(io.StringIO(r.content.decode("utf-8-sig")), dtype=str)
    for c in m.columns:
        m[c] = m[c].astype(str).str.replace("﻿", "", regex=False).str.strip()
    m["순번"] = pd.to_numeric(m["순번"], errors="coerce").fillna(0).astype(int)
    return m

# ─────────────────────────────────────────────────────────────
# ⚙️ 업무 설정 (신규 RPA PC 피킹지 업무) — 2026-12-03 추가
#   NAS RPA_log/rpa_설정.csv 의 실행시각·요일·받는사람을 고치면
#   RPA PC의 rpa_sync.py 가 10분 안에 mail.ini·작업 스케줄러에 적용하고
#   결과를 rpa_설정_적용.csv 로 올린다. 변경 이력은 rpa_설정_변경이력.csv
# ─────────────────────────────────────────────────────────────
SET_NAME, SET_RESULT, SET_HIST = "rpa_설정.csv", "rpa_설정_적용.csv", "rpa_설정_변경이력.csv"
SET_COLS = ["업무", "작업이름", "실행파일", "메일설정", "실행시각", "요일", "받는사람",
            "허용시작", "허용끝", "수정자", "수정일시"]
SET_EDIT = ["실행시각", "요일", "받는사람"]
SET_DAYS = ["월", "화", "수", "목", "금", "토", "일"]


def _nas_file_url(name):
    from urllib.parse import quote
    return st.secrets["nas"]["url"].rsplit("/", 1)[0] + "/" + quote(name)


def _nas_read(name):
    import requests
    cfg = st.secrets["nas"]
    r = requests.get(_nas_file_url(name), auth=(cfg["user"], cfg["password"]), timeout=15)
    if r.status_code == 404:
        return None
    r.raise_for_status()
    return r.content.decode("utf-8-sig")


def _nas_write(name, text):
    import requests
    cfg = st.secrets["nas"]
    r = requests.put(_nas_file_url(name), data=text.encode("utf-8-sig"),
                     auth=(cfg["user"], cfg["password"]), timeout=30)
    r.raise_for_status()


def _set_check(row):
    """rpa_sync.py 와 같은 기준으로 검사. (정리된 값, 오류문구) 반환"""
    t = str(row["실행시각"]).strip()
    m = re.fullmatch(r"(\d{1,2}):(\d{2})", t)
    if not m or int(m.group(1)) > 23 or int(m.group(2)) > 59:
        return None, f"실행시각 형식 오류 '{t}' (예: 01:15)"
    t = f"{int(m.group(1)):02d}:{m.group(2)}"
    lo, hi = str(row["허용시작"]).strip(), str(row["허용끝"]).strip()
    if not (lo <= t <= hi):
        return None, f"실행시각 {t} 는 허용 시간대({lo}~{hi}) 밖입니다 (출고일 계산이 달라짐)"
    d = str(row["요일"]).replace(" ", "").replace("·", ",")
    if d in ("", "매일"):
        d = "매일"
    else:
        ds = [x for x in d.split(",") if x]
        bad = [x for x in ds if x not in SET_DAYS]
        if bad:
            return None, f"요일 형식 오류 {','.join(bad)} (월,화,수,목,금,토,일 또는 매일)"
        ds = sorted(set(ds), key=SET_DAYS.index)
        d = "매일" if len(ds) == 7 else ",".join(ds)
    ms = [a.strip() for a in str(row["받는사람"]).replace(",", ";").split(";") if a.strip()]
    if not ms:
        return None, "받는사람이 비어 있습니다"
    bad = [a for a in ms if not re.fullmatch(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", a)]
    if bad:
        return None, f"메일 주소 형식 오류: {', '.join(bad)}"
    return {"실행시각": t, "요일": d, "받는사람": "; ".join(ms)}, ""


# 센터 구분: 음성 = 기존 업무마스터.csv, 용인 = 업무마스터_용인.csv (신규 RPA PC 피킹지, 2026-12-03)
SITE_MASTER = {"음성": "업무마스터.csv", "용인": "업무마스터_용인.csv"}


def _cycle_from_days(days):
    d = str(days).replace(" ", "")
    if d in ("", "매일"):
        return "7회/주"
    ds = [x for x in d.split(",") if x]
    return f"{len(ds)}회/주({','.join(ds)})"


@st.cache_data(ttl=60)
def load_yongin_settings():
    """NAS rpa_설정.csv → 업무별 실행시각·요일 (용인 화면 실행시간 칸과 마스터 대체용)"""
    import io as _io
    t = _nas_read(SET_NAME)
    if not t:
        return pd.DataFrame(columns=SET_COLS)
    return pd.read_csv(_io.StringIO(t), dtype=str, keep_default_na=False)


# 주기와 날짜로 '그 날이 구동일인지' 판정
def is_run_day(cycle, d):
    c = str(cycle)
    wd = d.weekday()  # 월=0 ... 일=6
    if "7회/주" in c:
        return True
    if "5회/주" in c:
        return wd < 5
    if "2,4주차 월요일" in c:
        return wd == 0 and (8 <= d.day <= 14 or 22 <= d.day <= 28)
    if "1회/월(01일)" in c:
        return d.day == 1
    if "1회/월(10일)" in c:
        return d.day == 10
    # N회/주(월,목)처럼 괄호 안에 요일이 콤마로 나열된 경우 → 그 요일에만 구동
    #   (월~금 같은 '~' 범위형은 위의 5회/주에서 이미 처리하므로 제외)
    m = re.search(r'\(([^)]*)\)', c)
    if "회/주" in c and m and '~' not in m.group(1):
        _wmap = {'월': 0, '화': 1, '수': 2, '목': 3, '금': 4, '토': 5, '일': 6}
        _days = [_wmap[ch] for ch in m.group(1) if ch in _wmap]
        if _days:
            return wd in _days
    return True

today = now_kst().date()
if 's_date' not in st.session_state: st.session_state.s_date = today - timedelta(days=6)
if 'e_date' not in st.session_state: st.session_state.e_date = today
# 계정별 화면 권한 (Streamlit secrets [roles]: 아이디 = "음성" / "용인" / "전체", 없으면 "음성")
def get_role(uid):
    try:
        r = str(dict(st.secrets["roles"]).get(uid, "음성")).strip()
    except Exception:
        r = "음성"
    return r if r in ("음성", "용인", "전체") else "음성"


st.session_state.role = get_role(st.session_state.user_id)
if st.session_state.role in ("음성", "용인"):
    st.session_state.site = st.session_state.role          # 한 센터 권한이면 그 센터만
elif 'site' not in st.session_state:
    st.session_state.site = "음성"

try:
    f_df = load_rpa_log_from_nas(st.session_state.s_date, st.session_state.e_date)
except Exception as ex:
    st.error(f"로그 데이터를 불러오지 못했습니다. ({type(ex).__name__})")
    f_df = pd.DataFrame(columns=['RPA명', '실행주기', '수행시간', '주관부서', '날짜', '상태', '구동시간', '에러내용', 'hour', '날짜_표시'])

try:
    master_df = load_master_from_nas(SITE_MASTER[st.session_state.site])
except Exception:
    master_df = pd.DataFrame(columns=['순번', 'RPA명', '주관부서', '실행주기'])

yg_set = pd.DataFrame(columns=SET_COLS)
if st.session_state.site == "음성":
    # 음성 화면은 기존과 같게 — 용인 업무 로그는 빼고 집계
    try:
        _yg_names = set(load_master_from_nas(SITE_MASTER["용인"])["RPA명"])
    except Exception:
        try:
            _yg_names = set(load_yongin_settings()["업무"])
        except Exception:
            _yg_names = set()
    f_df = f_df[~f_df["RPA명"].isin(_yg_names)].copy()
elif st.session_state.site == "용인":
    try:
        yg_set = load_yongin_settings()
    except Exception:
        pass
    if master_df.empty and not yg_set.empty:        # 용인 마스터 파일이 없으면 업무 설정 파일로 대신 만듦
        master_df = pd.DataFrame({
            "순번": range(1, len(yg_set) + 1), "RPA명": yg_set["업무"], "주관부서": "물류영업팀",
            "실행주기": yg_set["요일"].map(_cycle_from_days), "실행시간": yg_set["실행시각"]})
    # 용인 화면은 용인 업무 로그만
    f_df = f_df[f_df["RPA명"].isin(master_df["RPA명"])].copy()
    # 실행시간은 업무 설정(대시보드에서 바꾼 값)을 우선 표시
    if not yg_set.empty and "RPA명" in master_df.columns:
        _t = dict(zip(yg_set["업무"], yg_set["실행시각"]))
        _d = dict(zip(yg_set["업무"], yg_set["요일"]))
        master_df["실행시간"] = [_t.get(n, master_df.loc[i, "실행시간"] if "실행시간" in master_df.columns else "-")
                              for i, n in zip(master_df.index, master_df["RPA명"])]
        master_df["실행주기"] = [_cycle_from_days(_d[n]) if n in _d else c
                              for n, c in zip(master_df["RPA명"], master_df["실행주기"])]

col_left, col_right = st.columns([1, 1], vertical_alignment="center")

with col_left:
    st.markdown(f"""
        <div class="header-wrapper">
            <img src="data:image/png;base64,{logo_base64}" width="200">
            <div style="background-color: #4A90E2; width: 4px; height: 38px; border-radius: 2px;"></div>
            <div>
                <h1 style="margin: 0; font-size: 38px; font-weight: 900; color: #1E2732; line-height:1;">
                    RPA <span style="color: #4A90E2;">DASHBOARD</span>
                </h1>
                <p style="margin: 0; font-size: 13px; color: #888; font-weight: 700;">접속 계정: {st.session_state.user_id.upper()} · {st.session_state.site}센터</p>
            </div>
        </div>
    """, unsafe_allow_html=True)

with col_right:
    is_all = st.session_state.role == "전체"
    btn_col = st.columns(([1, 1] if is_all else []) + [1, 1, 1, 1.2, 4.5])
    k = 0
    if is_all:
        # 센터 선택(전체 권한만): 음성 = 기존 업무, 용인 = 신규 RPA PC 피킹지 업무 (선택된 쪽은 파란 버튼)
        if btn_col[0].button("음성", type="primary" if st.session_state.site == "음성" else "secondary"):
            st.session_state.site = "음성"
            st.rerun()
        if btn_col[1].button("용인", type="primary" if st.session_state.site == "용인" else "secondary"):
            st.session_state.site = "용인"
            st.rerun()
        k = 2
    if btn_col[k].button("오늘"):
        st.session_state.s_date, st.session_state.e_date = today, today
        st.rerun()
    if btn_col[k + 1].button("7일"):
        st.session_state.s_date, st.session_state.e_date = today - timedelta(days=6), today
        st.rerun()
    if btn_col[k + 2].button("30일"):
        st.session_state.s_date, st.session_state.e_date = today - timedelta(days=29), today
        st.rerun()
    if btn_col[k + 3].button("로그아웃"):
        st.session_state.logged_in = False
        st.session_state.pop("site", None)
        st.rerun()

    with btn_col[k + 4]:
        sub_col1, sub_col2, sub_col3 = st.columns([3, 1, 1])
        picked = sub_col1.date_input("날짜", [st.session_state.s_date, st.session_state.e_date], label_visibility="collapsed", key="date_picker_input")
        if sub_col2.button("조회"):
            if isinstance(picked, (list, tuple)) and len(picked) == 2:
                st.session_state.s_date, st.session_state.e_date = picked[0], picked[1]
                st.rerun()
        if sub_col3.button("새로고침", help="로그아웃 없이 최신 로그를 다시 불러옵니다"):
            st.cache_data.clear()
            st.rerun()

    total_succ = len(f_df[f_df['상태'] == '성공'])
    total_fail = len(f_df[f_df['상태'] == '오류'])
    m_col = st.columns([1, 1, 1])
    m_col[0].metric("실행 업무", f"{f_df['RPA명'].nunique()}개")
    m_col[1].metric("총 성공 건수", f"{total_succ}건")
    m_col[2].metric("총 실패 건수", f"{total_fail}건")

st.markdown("<hr>", unsafe_allow_html=True)

# ⚙️ 업무 설정 — 용인 화면 맨 위 (헤더 바로 아래)
if st.session_state.site == "용인":
  with st.expander("⚙️ 업무 설정 (신규 RPA PC 피킹지) — 실행 시각 · 요일 · 받는 사람"):
      try:
          set_text = _nas_read(SET_NAME)
      except Exception as ex:
          set_text = None
          st.error(f"설정 파일을 불러오지 못했습니다. ({type(ex).__name__})")
      if set_text is None:
          st.info("NAS에 rpa_설정.csv 가 없습니다. RPA PC에서 설정동기화_처음실행.bat 을 먼저 실행하세요.")
      else:
          import io as _io
          set_df = pd.read_csv(_io.StringIO(set_text), dtype=str, keep_default_na=False)
          for _c in SET_COLS:
              if _c not in set_df.columns:
                  set_df[_c] = ""
          set_df = set_df[SET_COLS]

          # RPA PC 적용 결과
          try:
              res_text = _nas_read(SET_RESULT)
          except Exception:
              res_text = None
          if res_text:
              res_df = pd.read_csv(_io.StringIO(res_text), dtype=str, keep_default_na=False)
              res_map = {r["작업이름"]: r for _, r in res_df.iterrows()}
          else:
              res_map = {}

          st.caption("고칠 수 있는 칸: 실행시각(HH:MM), 요일(매일 또는 월,수,금 처럼 쉼표로), 받는사람(; 로 구분). "
                     "저장하면 RPA PC에 10분 안에 적용되고, 아래 '적용 상태'에서 결과를 확인할 수 있습니다. "
                     "허용 시간대를 벗어난 시각은 출고일 계산이 달라지므로 저장되지 않습니다.")
          view = set_df[["업무", "실행시각", "요일", "받는사람", "허용시작", "허용끝", "수정자", "수정일시"]].copy()
          view["허용 시간대"] = view["허용시작"] + "~" + view["허용끝"]
          view["적용 상태"] = [
              (lambda r: f"{r['상태']} ({r['확인일시']})" + (f" — {r['내용']}" if r['상태'] == '실패' else "")
               if r is not None else "확인 전")(res_map.get(n)) for n in set_df["작업이름"]]
          view["다음 실행"] = [res_map[n]["다음실행"] if n in res_map else "-" for n in set_df["작업이름"]]
          view = view[["업무", "실행시각", "요일", "받는사람", "허용 시간대", "적용 상태", "다음 실행", "수정자", "수정일시"]]

          edited = st.data_editor(
              view, key="set_editor", hide_index=True, width="stretch", num_rows="fixed",
              disabled=["업무", "허용 시간대", "적용 상태", "다음 실행", "수정자", "수정일시"],
              column_config={
                  "실행시각": st.column_config.TextColumn("실행시각", width="small"),
                  "요일": st.column_config.TextColumn("요일", width="small"),
                  "받는사람": st.column_config.TextColumn("받는사람", width="large"),
              })

          if st.session_state.get("set_msg"):
              st.success(st.session_state.pop("set_msg"))
          if st.button("💾 저장", key="set_save"):
              errors, changes, new_df = [], [], set_df.copy()
              for i in range(len(set_df)):
                  before = {k: set_df.iloc[i][k] for k in SET_EDIT}
                  after_raw = {k: edited.iloc[i][k] for k in SET_EDIT}
                  if all(str(before[k]).strip() == str(after_raw[k]).strip() for k in SET_EDIT):
                      continue
                  row = dict(set_df.iloc[i])
                  row.update(after_raw)
                  val, err = _set_check(row)
                  if err:
                      errors.append(f"[{row['업무']}] {err}")
                      continue
                  diff = [k for k in SET_EDIT if str(before[k]).strip() != val[k]]
                  if not diff:
                      continue
                  stamp = now_kst().strftime("%Y-%m-%d %H:%M")
                  for k in SET_EDIT:
                      new_df.iat[i, SET_COLS.index(k)] = val[k]
                  new_df.iat[i, SET_COLS.index("수정자")] = st.session_state.user_id
                  new_df.iat[i, SET_COLS.index("수정일시")] = stamp
                  for k in diff:
                      changes.append([stamp, st.session_state.user_id, row["업무"], k, before[k], val[k]])
              if errors:
                  st.error("저장하지 않았습니다. 아래를 고쳐 주세요.\n\n" + "\n\n".join(errors))
              elif not changes:
                  st.info("바뀐 내용이 없습니다.")
              else:
                  try:
                      if _nas_read(SET_NAME) != set_text:       # 화면을 연 뒤 다른 사람이 먼저 저장한 경우
                          st.error("다른 사용자가 먼저 설정을 바꿨습니다. '새로고침' 후 다시 수정해 주세요.")
                      else:
                          _nas_write(SET_NAME, new_df.to_csv(index=False, lineterminator="\r\n"))
                          hist_cols = ["일시", "수정자", "업무", "항목", "이전", "변경"]
                          old_hist = _nas_read(SET_HIST)
                          hist_df = (pd.read_csv(_io.StringIO(old_hist), dtype=str, keep_default_na=False)
                                     if old_hist else pd.DataFrame(columns=hist_cols))
                          hist_df = pd.concat([hist_df, pd.DataFrame(changes, columns=hist_cols)], ignore_index=True)
                          _nas_write(SET_HIST, hist_df.to_csv(index=False, lineterminator="\r\n"))
                          st.session_state.set_msg = f"{len(changes)}건 저장했습니다. RPA PC에 10분 안에 적용됩니다."
                          st.rerun()
                  except Exception as ex:
                      st.error(f"저장 실패: {type(ex).__name__} {ex}")

          try:
              hist_text = _nas_read(SET_HIST)
          except Exception:
              hist_text = None
          if hist_text:
              st.write("##### 📝 변경 이력 (최근 20건)")
              h = pd.read_csv(_io.StringIO(hist_text), dtype=str, keep_default_na=False)
              st.dataframe(h.iloc[::-1].head(20), hide_index=True, width="stretch")
  st.markdown("<hr>", unsafe_allow_html=True)

title_col, dl_col = st.columns([5, 1], vertical_alignment="center")
title_col.write(f"#### 📋 항목별 구동 현황 ({st.session_state.s_date} ~ {st.session_state.e_date})")

if not f_df.empty:
    log_df = f_df.copy()
    log_df['날짜'] = log_df['날짜'].astype(str)
    log_df = log_df.sort_values(['날짜', '수행시간'])[['날짜', '수행시간', 'RPA명', '실행주기', '주관부서', '상태', '구동시간', '에러내용', '수신인', '참조인']]
    log_df = log_df.rename(columns={'구동시간': '구동시간(초)'})
    log_csv = log_df.to_csv(index=False).encode('utf-8-sig')
    dl_col.download_button("📥 로그 다운로드", data=log_csv,
        file_name=f"rpa_log_{st.session_state.s_date}_{st.session_state.e_date}.csv", mime="text/csv")

# 조회가 '하루'인지 여부 → 하루면(과거 포함) 그날 기준 구동일/로그없음 판정
is_single_day = (st.session_state.s_date == st.session_state.e_date)
view_day = st.session_state.s_date  # 판정 기준 날짜 = 조회한 그 날

if master_df.empty:
    st.warning(f"업무 마스터({SITE_MASTER[st.session_state.site]})를 불러오지 못했습니다. NAS의 RPA_log 폴더에 파일이 있는지 확인하세요.")
    rpa_options = []
else:
    rpa_options = master_df.sort_values("순번")["RPA명"].tolist()
    rows_html = []
    for _, mrow in master_df.sort_values("순번").iterrows():
        name = mrow["RPA명"]
        cycle = mrow["실행주기"]
        dept = mrow["주관부서"]
        seq = mrow["순번"]
        run_sched = (str(mrow.get("실행시간", "")).strip() or "-") if "실행시간" in mrow else "-"  # 마스터의 예정 실행시간

        logs = f_df[f_df["RPA명"] == name]
        # 수행시간: 로그에서 가져옴 (가장 이른 수행시간), 로그 없으면 "-"
        run_time = logs.sort_values("수행시간")["수행시간"].iloc[0] if len(logs) > 0 else "-"

        # --- 재기동: 로그의 '재기동' 칸(업로더가 채움)을 그대로 읽음 ---
        #   재기동 칸에 값(재기동 시각)이 들어있는 행 = 그날 2번째 이후 실행
        if len(logs) > 0 and '재기동' in logs.columns:
            _restart = logs[logs['재기동'].astype(str).str.strip() != '']
        else:
            _restart = logs.iloc[0:0]
        # 재기동 전용 열 표시 (단일일: 재기동 시각들 / 기간: 재기동 횟수 / 없으면 "-")
        if is_single_day and len(_restart) > 0:
            _times = sorted(_restart['재기동'].astype(str).str.strip().tolist())
            restart_cell = "<span style='color:#2457C5; font-weight:bold;'>↻ " + ", ".join(_times) + "</span>"
        elif (not is_single_day) and len(_restart) > 0:
            restart_cell = f"<span style='color:#2457C5; font-weight:bold;'>↻ {len(_restart)}회</span>"
        else:
            restart_cell = "-"
        succ_count = len(logs[logs["상태"] == "성공"])
        fail_count = len(logs[logs["상태"] == "오류"])
        err_list = logs[logs["상태"] == "오류"]["에러내용"].unique()
        err_txt = err_list[0] if len(err_list) > 0 else "-"

        if is_single_day:
            if not is_run_day(cycle, view_day):
                status_html = "<span style='color:#888;'>구동일 아님</span>"
                err_cell = "-"
            elif len(logs) == 0:
                status_html = "<span style='color:#e67e22; font-weight:bold;'>로그 없음</span>"
                err_cell = "-"
            else:
                status_html = (f"<span style='color:#28a745; font-weight:bold;'>성공({succ_count})</span>, "
                               f"<span style='color:#dc3545; font-weight:bold;'>실패({fail_count})</span>")
                err_cell = f"<div class='error-red'>{err_txt}</div>" if fail_count > 0 else "-"
        else:
            if len(logs) == 0:
                status_html = "<span style='color:#888;'>-</span>"
                err_cell = "-"
            else:
                status_html = (f"<span style='color:#28a745; font-weight:bold;'>성공({succ_count})</span>, "
                               f"<span style='color:#dc3545; font-weight:bold;'>실패({fail_count})</span>")
                err_cell = f"<div class='error-red'>{err_txt}</div>" if fail_count > 0 else "-"

        avg_time = int(logs["구동시간"].mean()) if len(logs) > 0 else 0
        avg_cell = f"{avg_time}초" if len(logs) > 0 else "-"

        # 수신인/참조인: 로그에 값이 있는 건(주로 성공 건) 중 가장 최근 것
        # ※ 참조인(cc_cell)은 현재 표에서 '숨김' 상태입니다. 데이터는 그대로 읽고 있으니,
        #    다시 보이게 하려면 (1) <thead>에 참조인 <th> 1줄, (2) 바디 <tr>에 참조인 <td> 1줄만 추가하면 됩니다.
        #    (각 위치에 "[참조인 열]" 주석 표시해 둠)
        recv_cell, cc_cell = "-", "-"
        if len(logs) > 0 and '수신인' in logs.columns:
            _with = logs[logs['수신인'].astype(str).str.strip() != '']
            if len(_with) > 0:
                _last = _with.sort_values(['날짜', '수행시간']).iloc[-1]
                recv_cell = str(_last.get('수신인', '')).replace('/', ', ') or "-"
                cc_cell = str(_last.get('참조인', '')).replace('/', ', ') or "-"

        rows_html.append(f"""<tr>
        <td>{seq}</td>
        <td><div class='left-text'>{name}</div></td>
        <td>{cycle}</td>
        <td>{run_sched}</td>
        <td>{run_time}</td>
        <td>{status_html}</td>
        <td>{restart_cell}</td>
        <td>{avg_cell}</td>
        <td>{err_cell}</td>
        <!-- [수신인 열] 숨김 (로그·다운로드에는 그대로 있음). 다시 보이게 하려면 → <td class='left-text'>{{recv_cell}}</td> -->
        <!-- [참조인 열] 복구: 다음 줄을 살리면 됨 → <td class='left-text'>{{cc_cell}}</td> -->
        <td><b>{dept}</b></td>
    </tr>""")

    status_col_title = "상태" if is_single_day else "상태 (기간 합산)"
    table_html = f"""
<table class='agg-table'>
    <thead>
        <tr>
            <th style='width: 50px;'>순번</th>
            <th style='width: 340px;'>RPA명</th>
            <th style='width: 150px;'>실행주기</th>
            <th style='width: 80px;'>실행시간</th>
            <th style='width: 80px;'>수행시간</th>
            <th style='width: 150px;'>{status_col_title}</th>
            <th style='width: 110px;'>재기동</th>
            <th style='width: 100px;'>평균구동시간</th>
            <th style='width: 300px;'>에러내용</th>
            <!-- [수신인 열] 숨김. 다시 보이게 하려면 → <th style='width: 160px;'>수신인</th> -->
            <!-- [참조인 열] 복구: 다음 줄을 살리면 됨 → <th style='width: 200px;'>참조인</th> -->
            <th style='width: 120px;'>주관부서</th>
        </tr>
    </thead>
    <tbody>
"""
    table_html += "".join(rows_html)
    table_html += "</tbody></table>"
    st.write(table_html, unsafe_allow_html=True)

if rpa_options:
    # 상세 내역
    with st.expander("🔍 RPA 상세 내역 보기 (업무별 실행 이력)"):
        sel_rpa = st.selectbox("업무 선택", rpa_options)
        detail = f_df[f_df['RPA명'] == sel_rpa].sort_values(['날짜', '수행시간']).reset_index(drop=True)

        d_succ = len(detail[detail['상태'] == '성공'])
        d_fail = len(detail[detail['상태'] == '오류'])
        d_avg = int(detail[detail['상태'] == '성공']['구동시간'].mean()) if d_succ > 0 else 0

        dm = st.columns(4)
        dm[0].metric("총 실행", f"{len(detail)}건")
        dm[1].metric("성공", f"{d_succ}건")
        dm[2].metric("실패", f"{d_fail}건")
        dm[3].metric("평균 구동시간", f"{d_avg}초")

        if detail['날짜'].nunique() > 1:
            d_trend = detail.groupby('날짜_표시').apply(
                lambda x: pd.Series({'성공': len(x[x['상태'] == '성공']), '실패': len(x[x['상태'] == '오류'])}),
                include_groups=False).reset_index()
            fig_detail = go.Figure()
            fig_detail.add_trace(go.Scatter(x=d_trend['날짜_표시'], y=d_trend['성공'], name='성공', mode='lines+markers', line=dict(color='#28a745')))
            fig_detail.add_trace(go.Scatter(x=d_trend['날짜_표시'], y=d_trend['실패'], name='실패', mode='lines+markers', line=dict(color='#dc3545')))
            fig_detail.update_layout(height=250, margin=dict(l=0, r=0, t=10, b=10), hovermode="x unified",
                                     legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
                                     yaxis=dict(dtick=1))
            st.plotly_chart(fig_detail, width="stretch")

        detail_html = """
<table class='agg-table'>
    <thead>
        <tr>
            <th style='width: 100px;'>날짜</th>
            <th style='width: 80px;'>수행시간</th>
            <th style='width: 80px;'>상태</th>
            <th style='width: 100px;'>구동시간</th>
            <th>에러내용</th>
        </tr>
    </thead>
    <tbody>
"""
        for _, r in detail.iterrows():
            if r['상태'] == '성공':
                stat_html = "<span style='color:#28a745; font-weight:bold;'>성공</span>"
                err_html = "-"
            else:
                stat_html = "<span style='color:#dc3545; font-weight:bold;'>실패</span>"
                err_html = f"<span class='error-red'>{r['에러내용']}</span>"
            detail_html += f"""<tr>
        <td>{r['날짜']}</td>
        <td>{r['수행시간']}</td>
        <td>{stat_html}</td>
        <td>{r['구동시간']}초</td>
        <td class='left-text'>{err_html}</td>
    </tr>"""
        detail_html += "</tbody></table>"
        st.write(detail_html, unsafe_allow_html=True)

c1, c2 = st.columns([1.5, 1])
with c1:
    st.write("#### 📊 날짜별 실행 및 오류 추세")
    if not f_df.empty:
        trend = f_df.groupby('날짜_표시').apply(lambda x: pd.Series({'실행': len(x[x['상태']=='성공']), '오류': len(x[x['상태']=='오류'])}), include_groups=False).reset_index()
        fig_mix = go.Figure()
        fig_mix.add_trace(go.Bar(x=trend['날짜_표시'], y=trend['실행'], name='성공(실행)', marker_color='#4A90E2', width=0.3))
        fig_mix.add_trace(go.Scatter(x=trend['날짜_표시'], y=trend['오류'], name='오류건수', mode='lines+markers', line=dict(color='#D0021B')))
        fig_mix.update_layout(height=320, margin=dict(l=0, r=0, t=10, b=10), hovermode="x unified", legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0))
        st.plotly_chart(fig_mix, width="stretch")

with c2:
    st.write("#### 🍩 상태 비중(전체 수행횟수(성공+오류))")
    if not f_df.empty:
        status_cnt = f_df['상태'].value_counts()
        fig_pie = go.Figure(data=[go.Pie(labels=status_cnt.index, values=status_cnt.values, hole=0.6, marker=dict(colors=['#28a745', '#dc3545']))])
        fig_pie.update_layout(height=320, margin=dict(t=30, b=0, l=0, r=0), showlegend=False, annotations=[dict(text=f"<b>{len(f_df)}</b>", x=0.5, y=0.5, font=dict(size=30), showarrow=False)])
        st.plotly_chart(fig_pie, width="stretch")

st.markdown("---")
st.write("#### ⏰ 시간대별 실행 현황 ")

if not f_df.empty:
    hr_detail = f_df.groupby(['hour', 'RPA명']).size().reset_index(name='count')

    def get_hover_text(hour, df):
        sub = df[df['hour'] == hour]
        if sub.empty: return f"<b>{hour}시</b><br>실행 내역 없음"
        lines = [f"• {row['RPA명']}: {row['count']}건" for _, row in sub.iterrows()]
        total = sub['count'].sum()
        return f"<b>{hour}시 (총 {total}건)</b><br>" + "<br>".join(lines)

    hr_list = range(24)
    hover_texts = [get_hover_text(h, hr_detail) for h in hr_list]
    total_counts = [hr_detail[hr_detail['hour'] == h]['count'].sum() if h in hr_detail['hour'].values else 0 for h in hr_list]

    fig_hr = go.Figure(data=[go.Bar(x=list(hr_list), y=total_counts, hovertext=hover_texts, hoverinfo="text", marker_color='#4A90E2')])
    fig_hr.update_layout(height=300, margin=dict(l=0, r=0, t=10, b=10), xaxis=dict(dtick=1, title="시간(Hour)"), yaxis=dict(title="실행 건수"))
    st.plotly_chart(fig_hr, width="stretch")
