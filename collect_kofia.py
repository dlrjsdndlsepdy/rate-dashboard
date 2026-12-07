"""
KOFIA 민평만 따로 수집 (PC 실행기용, .github/workflows/kofia.yml 에서 실행).
KOFIA가 해외 데이터센터(GitHub 서버) 접속을 막아서, 한국 인터넷에 연결된 PC에서 받아 data/kofia.csv 에 쌓음.
수집할 날짜 = data/rates.csv(ECOS)에 있는 영업일. 빠진 날은 다음 실행 때 자동으로 채움.
"""
import os
import pandas as pd
import collect

rates = pd.read_csv(os.path.join(os.path.dirname(__file__), "data", "rates.csv"), parse_dates=["date"])
dates = pd.DatetimeIndex(rates["date"])
# 오늘 ECOS가 아직 안 올라왔어도 KOFIA 오늘 값은 받을 수 있게 오늘(평일) 날짜도 포함
today = pd.Timestamp.now(tz="Asia/Seoul").normalize().tz_localize(None)
if today.weekday() < 5 and today not in dates:
    dates = dates.append(pd.DatetimeIndex([today]))
collect.update_kofia(dates)
