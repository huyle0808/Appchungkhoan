# -*- coding: utf-8 -*-
"""Bấm mã cổ phiếu -> lấy số liệu từ Yahoo Finance -> nhận xét. Không cần API Key.
Cài  : pip install yfinance
Chạy : streamlit run app_yahoo.py
"""
from pathlib import Path
from statistics import median
import pandas as pd
import streamlit as st
import yfinance as yf

NHOM = {
    "Ngân hàng": ["VCB", "BID", "CTG", "TCB", "MBB", "ACB", "VPB", "STB",
                  "HDB", "TPB", "VIB", "SHB", "LPB", "MSB", "OCB"],
    "Công nghệ": ["FPT", "CMG", "ELC"],
    "Tiêu dùng, bán lẻ": ["VNM", "MSN", "SAB", "MWG", "PNJ", "FRT", "DGW"],
    "Thép": ["HPG", "HSG", "NKG", "TLH", "SMC"],
    "Bất động sản": ["VHM", "VIC", "VRE", "KDH", "PDR", "NVL", "DXG", "NLG", "DIG"],
    "Chứng khoán": ["SSI", "VND", "HCM", "VCI", "VIX", "FTS", "BSI", "CTS"],
    "Dầu khí, điện": ["GAS", "PLX", "PVD", "POW", "REE", "GEG", "NT2"],
}

# Tỷ lệ nợ xấu (%) tại 30/9/2026, lấy từ báo chí. Sửa/bổ sung bằng file noxau.csv (cột: ma,no_xau).
NO_XAU = {"VCB": 0.71, "ACB": 1.19, "CTG": 1.20, "TCB": 1.27, "MBB": 1.67,
          "BID": 1.85, "TPB": 2.10, "HDB": 2.55}
try:
    _d = pd.read_csv(Path(__file__).parent / "noxau.csv", sep=None, engine="python", encoding="utf-8-sig")
    for _m, _v in zip(_d["ma"], pd.to_numeric(_d["no_xau"].astype(str).str.replace(",", "."), errors="coerce")):
        if pd.notna(_v):
            NO_XAU[str(_m).strip().upper()] = float(_v)
except Exception:
    pass

def so(x):
    try:
        v = float(x)
        return None if v != v else v
    except (TypeError, ValueError):
        return None

@st.cache_data(ttl=1800, show_spinner=False)
def lay_gia(ma):
    h = yf.Ticker(f"{ma}.VN").history(period="2y")
    return h["Close"].dropna() if len(h) else pd.Series(dtype=float)

@st.cache_data(ttl=86400, show_spinner=False)
def lay_chi_so(ma):
    try:
        i = yf.Ticker(f"{ma}.VN").info or {}
    except Exception:
        return {}
    return {"pe": so(i.get("trailingPE")), "pb": so(i.get("priceToBook")),
            "roe": so(i.get("returnOnEquity")), "tang_truong": so(i.get("earningsGrowth"))}

def trung_vi_nhom(ma):
    """P/E, P/B giữa của các mã cùng nhóm (cần ít nhất 2 mã khác có số)."""
    nhom = next((v for v in NHOM.values() if ma in v), [])
    khac = [lay_chi_so(m) for m in nhom if m != ma]
    out = {}
    for k in ("pe", "pb"):
        v = [x[k] for x in khac if x.get(k) and x[k] > 0]
        out[k] = median(v) if len(v) >= 2 else None
    return out

def danh_gia(tq, gia, g_eps):
    """Trả về (kết luận, điểm, danh sách lý do, danh sách thiếu)."""
    diem, ly_do, thieu = 0, [], []
    nganh = tq.get("industry") or {}
    for k, ten in (("pe", "P/E"), ("pb", "P/B")):
        v, tb = so(tq.get(k)), so(nganh.get(k))
        if v is None or tb is None or tb <= 0:
            thieu.append(f"{ten} so với nhóm"); continue
        if v <= 0:
            diem -= 1; ly_do.append(f"🚩 {ten} âm ({v:.2f}): doanh nghiệp lỗ hoặc vốn âm"); continue
        if v < 0.9 * tb:   d, dau = 1, "✅ thấp hơn"
        elif v > 1.1 * tb: d, dau = -1, "🚩 cao hơn"
        else:              d, dau = 0, "➖ ngang"
        diem += d; ly_do.append(f"{dau} nhóm: {ten} {v:.2f} (nhóm {tb:.2f})")
    roe = so(tq.get("roe"))
    if roe is None:
        thieu.append("ROE")
    else:
        roe = roe / 100 if abs(roe) > 1.5 else roe
        d = 1 if roe >= 0.15 else -1 if roe < 0.08 else 0
        diem += d; ly_do.append(f"{'✅' if d > 0 else '🚩' if d < 0 else '➖'} ROE {roe:.1%}")
    if g_eps is None:
        thieu.append("tăng trưởng lợi nhuận")
    else:
        d = 1 if g_eps > 0.10 else -1 if g_eps < 0 else 0
        diem += d; ly_do.append(f"{'✅' if d > 0 else '🚩' if d < 0 else '➖'} Tăng trưởng lợi nhuận {g_eps:+.1%}")
    duoi_ma200 = False
    if len(gia) < 200:
        thieu.append("giá đủ 200 phiên")
    else:
        p, ma200, sau_thang = gia.iloc[-1], gia.tail(200).mean(), gia.iloc[-1] / gia.iloc[-126] - 1
        duoi_ma200 = p < ma200
        diem += (-1 if duoi_ma200 else 1) + (1 if sau_thang > 0 else -1)
        ly_do.append(f"{'🚩 Giá dưới' if duoi_ma200 else '✅ Giá trên'} MA200 ({ma200:,.0f} đ)")
        ly_do.append(f"{'✅' if sau_thang > 0 else '🚩'} 6 tháng qua {sau_thang:+.1%}")
    if thieu:
        kl = "CHƯA ĐỦ DỮ LIỆU để kết luận"
    elif diem >= 3 and not duoi_ma200:
        kl = "ĐÁNG CÂN NHẮC mua từng phần"
    elif diem >= 0:
        kl = "THEO DÕI, chưa nên mua vội"
    else:
        kl = "CHƯA NÊN MUA"
    return kl, diem, ly_do, thieu

def phan_tram(x):
    if x is None:
        return None
    # Yahoo trả dạng thập phân: 0.18 = 18%
    return round(x * 100, 1)

def mot_dong(m):
    try:
        gia = lay_gia(m)
        tq = dict(lay_chi_so(m))
        tq["industry"] = trung_vi_nhom(m)
        kl, diem, _, thieu = danh_gia(tq, gia, tq.get("tang_truong"))
    except Exception:
        return {"Mã": m, "Nhận xét": "Không lấy được số liệu"}
    d = {"Mã": m, "Giá (đ)": round(float(gia.iloc[-1])) if len(gia) else None,
         "Điểm": None if thieu else diem, "Nhận xét": kl,
         "P/E": round(tq["pe"], 2) if tq.get("pe") is not None else None,
         "P/B": round(tq["pb"], 2) if tq.get("pb") is not None else None,
         "ROE %": phan_tram(tq.get("roe")), "Tăng LN %": phan_tram(tq.get("tang_truong")),
         "6 tháng %": None, "So MA200 %": None}
    if m in NHOM["Ngân hàng"]:
        d["Nợ xấu %"] = NO_XAU.get(m)
    if len(gia) >= 126:
        d["6 tháng %"] = round(float(gia.iloc[-1] / gia.iloc[-126] - 1) * 100, 1)
    if len(gia) >= 200:
        d["So MA200 %"] = round(float(gia.iloc[-1] / gia.tail(200).mean() - 1) * 100, 1)
    return d

def tong_hop():
    st.divider()
    st.subheader("Tổng hợp theo ngành")
    cot = st.columns(3)
    for i, ten in enumerate(NHOM):
        if cot[i % 3].button(f"📊 {ten}", key=f"nhom_{ten}", use_container_width=True):
            st.session_state["nhom"] = ten
    ten = st.session_state.get("nhom")
    if not ten:
        return
    with st.spinner(f"Đang lấy số liệu nhóm {ten}, chờ một chút…"):
        df = pd.DataFrame([mot_dong(m) for m in NHOM[ten]])
    if "Điểm" in df.columns:
        df = df.sort_values("Điểm", ascending=False, na_position="last")
    st.markdown(f"**Nhóm {ten}**")
    st.dataframe(df, hide_index=True)
    giua = []
    for c in ("P/E", "P/B", "ROE %", "Tăng LN %", "6 tháng %", "Nợ xấu %"):
        if c in df.columns:
            v = pd.to_numeric(df[c], errors="coerce").dropna()
            if len(v):
                giua.append(f"{c}: {v.median():.2f}")
    st.write("Mức giữa của nhóm: " + " | ".join(giua))
    st.caption("P/E, P/B thấp là rẻ hơn. ROE, tăng lợi nhuận cao là tốt hơn. "
               "So MA200 âm là giá đang dưới trung bình 200 phiên. Ô trống là Yahoo thiếu số. "
               "Bấm vào tên cột để sắp xếp. Nợ xấu (30/9/2026, thấp là tốt) không tính vào điểm; "
               "ô trống là chưa có số, không phải bằng 0.")

def giao_dien():
    st.set_page_config(page_title="Chọn cổ phiếu", page_icon="📈", layout="wide")
    st.title("📈 Bấm mã cổ phiếu để xem nhận xét")
    for ten, ds in NHOM.items():
        st.caption(ten)
        cot = st.columns(8)
        for i, m in enumerate(ds):
            if cot[i % 8].button(m, key=f"{ten}_{m}", use_container_width=True):
                st.session_state["ma"] = m
    khac = st.text_input("Hoặc gõ mã sàn HOSE khác rồi Enter").upper().strip()
    if khac and khac != st.session_state.get("khac"):
        st.session_state["khac"] = khac
        st.session_state["ma"] = khac
    tong_hop()
    st.divider()
    ma = st.session_state.get("ma")
    if not ma:
        st.stop()
    try:
        with st.spinner(f"Đang lấy số liệu {ma} từ Yahoo…"):
            gia = lay_gia(ma)
            tq = dict(lay_chi_so(ma))
            tq["industry"] = trung_vi_nhom(ma)
    except Exception as e:
        st.error(f"Không lấy được số liệu: {e}"); st.stop()
    if gia.empty:
        st.error(f"Yahoo không có giá của {ma}."); st.stop()

    kl, diem, ly_do, thieu = danh_gia(tq, gia, tq.get("tang_truong"))
    st.subheader(f"{ma} • {gia.iloc[-1]:,.0f} đ • ngày {gia.index[-1]:%d/%m/%Y}")
    hop = st.success if kl.startswith("ĐÁNG") else st.error if kl.startswith("CHƯA NÊN") else st.warning
    hop(f"### {kl}")
    if thieu:
        st.write("Còn thiếu: " + ", ".join(thieu))
    else:
        st.write(f"Điểm: {diem:+d} (từ -6 đến +6)")
    for x in ly_do:
        st.markdown(f"- {x}")
    if ma in NHOM["Ngân hàng"]:
        nx = NO_XAU.get(ma)
        if nx is None:
            st.markdown("- ➖ Nợ xấu: chưa có số")
        else:
            st.markdown(f"- {'🚩' if nx >= 3 else '➖' if nx >= 2 else '✅'} Nợ xấu {nx:.2f}% (30/9/2026, không tính vào điểm)")
    st.line_chart(gia.tail(252))
    with st.expander("Số liệu gốc từ Yahoo (để đối chiếu)"):
        st.json(tq)
    st.caption("Số liệu Yahoo cho cổ phiếu Việt Nam có thể trễ, thiếu hoặc sai. "
               "Đây là quy tắc đơn giản, không phải khuyến nghị đầu tư.")

if __name__ == "__main__":
    giao_dien()
