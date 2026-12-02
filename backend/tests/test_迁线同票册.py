"""迁线同票册（正例）：迁后再核，旧空闲新可核。"""
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app
from app.modules import 外设迁线闸
from app.modules.总线外设闩 import 演示复位, 开会话, 关会话
from app.db import 连接

夹具 = Path(__file__).resolve().parent.parent.parent / "fixtures" / "迁线同票册.json"


def test_同票册正例迁后再核():
    c = 连接()
    r = 外设迁线闸.装同票册(c, str(夹具))
    assert r["核对位"] is True
    
    assert len(r["证据"]) == 3
    for 证 in r["证据"]:
        assert 证["迁线证据"] == "有"
        assert 证["差异键"] == f"{证['旧总线键']}|{证['新总线键']}"
    核 = 外设迁线闸.迁线核(c)
    assert 核["核对位"] is True
    assert 核["迁线错码"] == ""
    assert 核["双线占用"] == []
    c.close()


def test_同票迁线旧释新占同票():
    c = 连接()
    演示复位(c)
    开会话(c, "外设闪存")
    前 = c.execute("SELECT * FROM 总线台 WHERE 总线键='板甲:SPI0'").fetchone()
    旧租约号 = 前["持有租约"]
    r = 外设迁线闸.迁线(c, "外设闪存", "板甲:UART0", 幂等键="幂等-1")
    assert r["迁线证据"] == "有"
    旧租 = c.execute("SELECT * FROM 租约簿 WHERE 租约号=?", (旧租约号,)).fetchone()
    assert 旧租["态"] == "已释" and 旧租["释时"]
    新租 = c.execute("SELECT * FROM 租约簿 WHERE 租约号=?", (r["新租约号"],)).fetchone()
    assert 新租["态"] == "有效" and 新租["来源"] == "迁线"
    assert 新租["总线键"] == "板甲:UART0"
    s = c.execute(
        "SELECT * FROM 会话廊 WHERE 会话号=?", (新租["持有会话"],)
    ).fetchone()
    assert s["总线键"] == "板甲:UART0" and s["租约号"] == r["新租约号"] and s["态"] == "开"
    
    址 = c.execute(
        "SELECT 地址摘要 FROM 外设册 WHERE 外设号='外设闪存'"
    ).fetchone()[0]
    assert 址 == "0x00"
    
    again = 外设迁线闸.迁线(c, "外设闪存", "板甲:UART0", 幂等键="幂等-1")
    assert again["证据号"] == r["证据号"]
    c.close()


def test_空闲外设迁线无新租约但证据可核():
    c = 连接()
    演示复位(c)
    r = 外设迁线闸.迁线(c, "外设传感", "板甲:UART0")
    assert r["迁线证据"] == "有"
    assert r["新租约号"] == ""
    核 = 外设迁线闸.迁线核(c)
    assert 核["核对位"] is True
    p = c.execute(
        "SELECT 总线键 FROM 外设册 WHERE 外设号='外设传感'"
    ).fetchone()
    assert p["总线键"] == "板甲:UART0"
    c.close()


def test_迁后总线验核对位通过且无双线占用():
    with TestClient(app) as client:
        assert client.post("/演示/复位").status_code == 200
        client.post("/会话廊/开", json={"外设号": "外设闪存"})
        r = client.post(
            "/外设迁线/迁",
            json={"外设号": "外设闪存", "新总线键": "板甲:UART0"},
        )
        assert r.status_code == 200
        v = client.get("/总线验").json()
        assert v["核对位"] is True
        assert v["迁线错码"] == ""
        assert v["双线占用"] == []
        assert v["迁线证据数"] >= 1


def test_迁开同窗只许一笔_开写侧():
    c = 连接()
    演示复位(c)
    开会话(c, "外设闪存")  
    
    开会话(c, "外设传感")
    try:
        外设迁线闸.迁线(c, "外设闪存", "板甲:I2C1")
        assert False, "应失败闭"
    except 外设迁线闸.迁线异常 as e:
        assert "交错" in str(e)
    c.close()


def test_跨板禁迁与同线免迁():
    c = 连接()
    演示复位(c)
    开会话(c, "外设乙闪")
    try:
        外设迁线闸.迁线(c, "外设乙闪", "板甲:SPI0")
        assert False, "跨板应拒"
    except 外设迁线闸.迁线异常 as e:
        assert "跨板" in str(e)
    try:
        外设迁线闸.迁线(c, "外设闪存", "板甲:SPI0")
        assert False, "同线应拒"
    except 外设迁线闸.迁线异常 as e:
        assert "同线" in str(e)
    c.close()


def test_迁后关会话旧线仍空闲可点验():
    c = 连接()
    演示复位(c)
    s = 开会话(c, "外设闪存")
    外设迁线闸.迁线(c, "外设闪存", "板甲:UART0")
    关会话(c, s["会话号"])
    核 = 外设迁线闸.迁线核(c)
    assert 核["核对位"] is True
    旧台 = c.execute(
        "SELECT * FROM 总线台 WHERE 总线键='板甲:SPI0'"
    ).fetchone()
    新台 = c.execute(
        "SELECT * FROM 总线台 WHERE 总线键='板甲:UART0'"
    ).fetchone()
    assert 旧台["占用态"] == "空闲"
    assert 新台["占用态"] == "空闲"
    c.close()
