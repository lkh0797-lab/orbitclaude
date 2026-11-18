# -*- coding: utf-8 -*-
"""일봉 캐시 신선도(2026-10-14) — 그날 값이 굳는 평일 20:10(넥스트레이드 애프터마켓 끝) 전에 받은 캐시는 그 뒤 다시 받는다.
2026-10-13 19:02~19:04 에 받은 그날 값 7종목이 모두 다음 날 값과 달랐다(LG전자 179,200 → 178,300)."""
import os, sys, json, datetime as dt, importlib.util as ilu
import pytest

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
_sp = ilu.spec_from_file_location("재무_주가캐시_시험", os.path.join(BASE, "재무.py"))
FIN = ilu.module_from_spec(_sp); _sp.loader.exec_module(FIN)

D = dt.datetime


def test_last_final_weekdays_and_weekend():
    assert FIN.FINAL_AT == (20, 10)
    assert FIN.last_final(D(2026, 10, 14, 14, 0)) == D(2026, 10, 13, 20, 10)     # 수 장중 → 화 20:10
    assert FIN.last_final(D(2026, 10, 14, 19, 0)) == D(2026, 10, 13, 20, 10)     # 정규장 끝났어도 시간외 중
    assert FIN.last_final(D(2026, 10, 14, 20, 10)) == D(2026, 10, 14, 20, 10)
    assert FIN.last_final(D(2026, 10, 12, 9, 0)) == D(2026, 10, 9, 20, 10)       # 월 아침 → 금
    assert FIN.last_final(D(2026, 10, 11, 12, 0)) == D(2026, 10, 9, 20, 10)      # 일요일


def _cache_at(tmp_path, when, name="x.json"):
    p = tmp_path / name
    p.write_text("{}", encoding="utf-8")
    os.utime(p, (when.timestamp(), when.timestamp()))
    return str(p)


def test_cache_fetched_before_final_goes_stale(tmp_path):
    p = _cache_at(tmp_path, D(2026, 10, 13, 19, 2))                 # 화 19:02 — 정규장 뒤, 시간외 중(LG전자 사례)
    assert FIN._cache_ok(p, 86400, now=D(2026, 10, 13, 20, 0))
    assert not FIN._cache_ok(p, 86400, now=D(2026, 10, 13, 20, 11))  # 굳은 뒤 — 다시
    assert not FIN._cache_ok(p, 86400, now=D(2026, 10, 14, 15, 58)) # 예전 24시간 규칙이면 그대로 쓰던 때
    q = _cache_at(tmp_path, D(2026, 10, 13, 10, 0), "y.json")       # 장중
    assert FIN._cache_ok(q, 86400, now=D(2026, 10, 13, 15, 0))
    assert not FIN._cache_ok(q, 86400, now=D(2026, 10, 14, 9, 0))


def test_cache_fetched_after_final_kept_until_next_final(tmp_path):
    p = _cache_at(tmp_path, D(2026, 10, 13, 21, 43))
    assert FIN._cache_ok(p, 86400, now=D(2026, 10, 14, 15, 0))
    assert not FIN._cache_ok(p, 86400, now=D(2026, 10, 14, 20, 11))
    fri = _cache_at(tmp_path, D(2026, 10, 9, 21, 0), "f.json")      # 금 밤 → 주말엔 24시간 규칙만
    assert FIN._cache_ok(fri, 86400, now=D(2026, 10, 10, 12, 0))
    assert not FIN._cache_ok(fri, 86400, now=D(2026, 10, 10, 21, 1))
    assert not FIN._cache_ok(str(tmp_path / "없음.json"), 86400)


def test_write_json_is_whole(tmp_path):
    p = str(tmp_path / "y.json")
    FIN._write_json(p, {"20261013": 178300.0})
    assert json.load(open(p, encoding="utf-8")) == {"20261013": 178300.0}
    assert not [f for f in os.listdir(tmp_path) if f.endswith(".tmp")]


# ---------------------------------------------------------------- 주가를 받으면 같은 응답으로 일봉 캐시도(2026-11-19)
# 보컬 07:00 전 종목 일봉 루프를 끈 뒤(2026-10-09) .cache/ohlcv 가 대부분 10-20 께 멈춰 공포 국면 최신 후보의 20일 거래대금이 비었다.
HEAD = "[['날짜', '시가', '고가', '저가', '종가', '거래량', '외국인소진율']"
NAVER_TXT = HEAD + ',\n["20261117", 100, 110, 90, 105, 1000, 30.1],\n["20261118", 0, 0, 0, 108, 0, 30.2]\n]'
WANT_PX = {"20261117": 105.0, "20261118": 108.0}
WANT_OHLCV = {"20261117": [100.0, 110.0, 90.0, 105.0, 1000.0], "20261118": [108.0, 108.0, 108.0, 108.0, 0]}


class _Resp:
    def __init__(self, text):
        self.text = text

    def raise_for_status(self):
        pass


def _naver(monkeypatch, tmp_path, text=NAVER_TXT):
    """네이버 대신 text 를 주는 가짜 requests · 임시 캐시 폴더. 요청 params 목록을 돌려준다."""
    calls = []

    class Requests:
        @staticmethod
        def get(url, timeout=None, headers=None, params=None):
            calls.append(dict(params or {}))
            return _Resp(text)

    monkeypatch.setattr(FIN, "requests", Requests)
    monkeypatch.setattr(FIN, "PRICE_DIR", str(tmp_path / "price"))
    monkeypatch.setattr(FIN, "OHLCV_DIR", str(tmp_path / "ohlcv"))
    monkeypatch.delenv("GIUP_READONLY", raising=False)
    return calls


def _read(p):
    with open(p, encoding="utf-8") as fh:
        return json.load(fh)


def _old_file(p, text, days=30):
    p.parent.mkdir(exist_ok=True)
    p.write_text(text, encoding="utf-8")
    t = (D.now() - dt.timedelta(days=days)).timestamp()
    os.utime(p, (t, t))


def test_fetch_prices_also_stores_ohlcv_from_same_response(monkeypatch, tmp_path):
    calls = _naver(monkeypatch, tmp_path)
    assert FIN.fetch_prices("000001") == WANT_PX
    assert _read(tmp_path / "ohlcv" / "000001.json") == WANT_OHLCV           # 빈 시가 · 고가 · 저가 = 종가, 빈 거래량 = 0
    assert len(calls) == 1
    assert FIN.fetch_ohlcv("000001") == WANT_OHLCV                             # 같은 날 일봉은 다시 받지 않는다 — 요청 하나로 두 캐시
    assert len(calls) == 1


def test_side_write_has_fetch_ohlcv_format_and_same_request(monkeypatch, tmp_path):
    calls = _naver(monkeypatch, tmp_path)
    FIN.fetch_prices("000001")
    side = _read(tmp_path / "ohlcv" / "000001.json")
    os.remove(tmp_path / "ohlcv" / "000001.json")
    assert FIN.fetch_ohlcv("000001") == side                                   # fetch_ohlcv 가 직접 받은 것과 같은 모양
    same = [{k: v for k, v in c.items() if k != "endTime"} for c in calls]     # endTime = 오늘(자정을 넘겨 돌아도 같게 뺀다)
    assert len(calls) == 2 and same[0] == same[1]                              # 같은 시리즈를 묻는다 — 다르면 다른 봉이 일봉 캐시에 섞인다
    assert same[0] == {"symbol": "000001", "requestType": "1", "startTime": "20100101", "timeframe": "day"}


def test_cache_written_before_final_is_refreshed_after_it(monkeypatch, tmp_path):
    """FINAL_AT(평일 20:10) 갈래 — 그 전에 받은 일봉(장중 봉)은 굳은 뒤 주가를 받을 때 새로. 시계와 상관없이 last_final 을 고정."""
    _naver(monkeypatch, tmp_path)
    fin = D.now() - dt.timedelta(minutes=1)
    monkeypatch.setattr(FIN, "last_final", lambda now=None: fin)
    (tmp_path / "ohlcv").mkdir()
    before, after = tmp_path / "ohlcv" / "000001.json", tmp_path / "ohlcv" / "000002.json"
    for p, t in ((before, fin - dt.timedelta(minutes=1)), (after, fin + dt.timedelta(seconds=30))):
        p.write_text('{"20261118": [1, 1, 1, 1, 1]}', encoding="utf-8")
        os.utime(p, (t.timestamp(), t.timestamp()))
    FIN.fetch_prices("000001")
    FIN.fetch_prices("000002")
    assert _read(before) == WANT_OHLCV                                         # 굳기 전에 받은 것 — 새로
    assert _read(after) == {"20261118": [1, 1, 1, 1, 1]}                       # 굳은 뒤에 받은 것 — 그대로


def test_stale_ohlcv_refreshed_but_usable_one_left_alone(monkeypatch, tmp_path):
    _naver(monkeypatch, tmp_path)
    stale = tmp_path / "ohlcv" / "000001.json"
    _old_file(stale, '{"20261020": [1, 1, 1, 1, 1]}')                           # 10-20 에 멈춘 캐시
    FIN.fetch_prices("000001")
    assert _read(stale) == WANT_OHLCV
    fresh = tmp_path / "ohlcv" / "000002.json"
    fresh.write_text('{"20261118": [1, 1, 1, 1, 1]}', encoding="utf-8")         # 방금 받은 캐시(차트가 먼저) — 쓰지 않는다
    FIN.fetch_prices("000002")
    assert _read(fresh) == {"20261118": [1, 1, 1, 1, 1]}


def test_readonly_keeps_existing_ohlcv_file(monkeypatch, tmp_path):
    _naver(monkeypatch, tmp_path)
    monkeypatch.setenv("GIUP_READONLY", "1")                                  # 조회 전용 PC — 있는 파일은 만기와 상관없이 그대로
    p = tmp_path / "ohlcv" / "000001.json"
    _old_file(p, '{"20261020": [1, 1, 1, 1, 1]}')
    assert FIN.fetch_prices("000001") == WANT_PX                               # 주가 파일이 없어서 받았다
    assert _read(p) == {"20261020": [1, 1, 1, 1, 1]}


def test_no_side_write_for_short_history_or_empty_response(monkeypatch, tmp_path):
    _naver(monkeypatch, tmp_path)
    FIN.fetch_prices("000001", start="20200101")                              # 짧은 기록으로 일봉 캐시를 줄이지 않는다
    assert not (tmp_path / "ohlcv" / "000001.json").exists()
    _naver(monkeypatch, tmp_path, text=HEAD + "]")
    p = tmp_path / "ohlcv" / "000002.json"
    _old_file(p, '{"20261020": [1, 1, 1, 1, 1]}')
    assert FIN.fetch_prices("000002") == {}
    assert _read(p) == {"20261020": [1, 1, 1, 1, 1]}                          # 봉 없는 응답 — 있던 캐시를 비우지 않는다
    assert FIN.fetch_prices("000003") == {}
    assert not (tmp_path / "ohlcv" / "000003.json").exists()                  # 없던 캐시를 {} 로 만들지도 않는다(fetch_ohlcv 가 하루 동안 빈 봉을 쓰게 된다)


def test_ohlcv_write_failure_does_not_break_prices(monkeypatch, tmp_path, capsys):
    """Windows 에서 실제로 나는 실패 — 임시 파일을 다 쓴 뒤 os.replace 가 PermissionError(대상을 다른 쪽이 열어 둠)."""
    _naver(monkeypatch, tmp_path)
    real, tries = os.replace, []

    def locked(src, dst):
        if os.path.dirname(dst) == FIN.OHLCV_DIR:
            tries.append(dst)
            raise PermissionError(13, "다른 프로세스가 열어 둠")
        return real(src, dst)

    monkeypatch.setattr(FIN.os, "replace", locked)
    monkeypatch.setattr(FIN.time, "sleep", lambda s: None)
    assert FIN.fetch_prices("000003") == WANT_PX                               # 일봉 쓰기가 실패해도 주가는 그대로
    assert _read(tmp_path / "price" / "000003.json") == WANT_PX
    assert len(tries) == 5                                                     # 몇 번 쉬었다 다시
    assert os.listdir(tmp_path / "ohlcv") == []                                # 임시 파일도 남기지 않는다(Drive 폴더에 250KB 씩 쌓이지 않게)
    assert "일봉 캐시 쓰기 실패 000003" in capsys.readouterr().out              # 조용히 멈추지 않게 한 줄


def test_write_json_retries_locked_target_then_cleans_up(monkeypatch, tmp_path):
    p = str(tmp_path / "z.json")
    real, n = os.replace, []

    def flaky(src, dst):
        n.append(1)
        if len(n) < 3:
            raise PermissionError(13, "잠김")
        return real(src, dst)

    monkeypatch.setattr(FIN.os, "replace", flaky)
    monkeypatch.setattr(FIN.time, "sleep", lambda s: None)
    FIN._write_json(p, {"a": 1})                                               # 두 번 잠겼다가 세 번째에 된다
    assert _read(p) == {"a": 1} and len(n) == 3
    def always(src, dst):
        raise PermissionError(13, "잠김")

    monkeypatch.setattr(FIN.os, "replace", always)
    with pytest.raises(PermissionError):                                       # 끝내 못 쓰면 오류를 올린다(주가 쪽 부르는 곳은 예전처럼 본다)
        FIN._write_json(p, {"a": 2})
    assert _read(p) == {"a": 1}
    assert sorted(os.listdir(tmp_path)) == ["z.json"]                          # 임시 파일은 지웠다


def test_write_json_two_threads_same_file_stay_whole(tmp_path):
    """한 뷰어의 두 스레드가 같은 회사 일봉을 함께 쓸 때 — 예전 path.pid.tmp 는 한 임시 파일을 같이 써 깨진 JSON 을 남겼다."""
    import threading
    p = str(tmp_path / "w.json")
    big = [{str(20100101 + i): [i, i, i, i, k] for i in range(3000)} for k in (1, 2)]
    bar, errs = threading.Barrier(2), []

    def run(obj):
        try:
            for _ in range(15):
                bar.wait(timeout=10)
                FIN._write_json(p, obj)
        except Exception as e:                                                 # 실패하면 아래 assert 가 보인다 — 다른 쪽이 기다리다 멈추지 않게 깬다
            errs.append(e)
            bar.abort()

    ts = [threading.Thread(target=run, args=(o,)) for o in big]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    assert not errs
    assert _read(p) in big                                                     # 둘 중 하나가 온전히
    assert sorted(os.listdir(tmp_path)) == ["w.json"]
