"""迁线缺口册（负例）：剪证后再迁读按同票迁线臂收口。"""
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app
from app.db import 连接
from app.modules import 外设迁线闸
from app.modules.总线外设闩 import 演示复位, 开会话, 关会话
from app.modules.外设迁线闸 import 错码_半截

夹具 = Path(__file__).resolve().parent.parent.parent / "fixtures" / "迁线缺口册.json"


def test_缺口册逐例收口():
    c = 连接()
    r = 外设迁线闸.装缺口册(c, str(夹具))
    assert len(r["报告"]) == 3
    半截一, 半截二, 剪证例 = r["报告"]
    
    assert 半截一["半截错码"] == 错码_半截
    assert 半截一["核前错码"] == 错码_半截
    assert 半截一["挂回键"] == 半截一["预期挂回键"] == "板甲:SPI0"
    assert 半截一["核后核对位"] is True
    assert 半截二["挂回键"] == 半截二["预期挂回键"] == "板甲:I2C1"
    assert 半截二["核后核对位"] is True
    
    assert 剪证例["剪证核对位"] is False
    assert 剪证例["再迁整拒"] is not None
    assert "整拒" in 剪证例["再迁整拒"]
    assert 剪证例["关释后核对位"] is True
    assert 剪证例["挂回键"] == "板甲:SPI0"
    c.close()


def test_半截证落键未改_拉起仍挂旧键():
    c = 连接()
    演示复位(c)
    开会话(c, "外设闪存")
    try:
        外设迁线闸.迁线(c, "外设闪存", "板甲:I2C1", 断点="证落键未改")
        assert False
    except 外设迁线闸.迁线异常 as e:
        assert str(e) == 错码_半截
    
    p = c.execute(
        "SELECT 总线键 FROM 外设册 WHERE 外设号='外设闪存'"
    ).fetchone()
    assert p["总线键"] == "板甲:SPI0"
    核前 = 外设迁线闸.迁线核(c)
    assert 核前["核对位"] is False
    assert 核前["迁线错码"] == 错码_半截
    
    缺口 = c.execute("SELECT * FROM 迁线册 WHERE 态='缺口'").fetchall()
    assert any(d["外设号"] == "外设闪存" and d["错码"] == 错码_半截 for d in 缺口)
    拉 = 外设迁线闸.拉起(c)
    assert 拉["核对位"] is True
    p2 = c.execute(
        "SELECT 总线键 FROM 外设册 WHERE 外设号='外设闪存'"
    ).fetchone()
    assert p2["总线键"] == "板甲:SPI0"
    assert not c.execute("SELECT 1 FROM 迁线闸 LIMIT 1").fetchone()
    c.close()


def test_半截旧释未占_拉起恢复旧占用():
    c = 连接()
    演示复位(c)
    s = 开会话(c, "外设传感")
    旧租约号 = c.execute(
        "SELECT 持有租约 FROM 总线台 WHERE 总线键='板甲:I2C1'"
    ).fetchone()[0]
    try:
        外设迁线闸.迁线(c, "外设传感", "板甲:UART0", 断点="旧释未占")
        assert False
    except 外设迁线闸.迁线异常 as e:
        assert str(e) == 错码_半截
    核前 = 外设迁线闸.迁线核(c)
    assert 核前["迁线错码"] == 错码_半截
    
    新台 = c.execute(
        "SELECT * FROM 总线台 WHERE 总线键='板甲:UART0'"
    ).fetchone()
    assert 新台["占用态"] == "空闲"
    外设迁线闸.拉起(c)
    旧台 = c.execute(
        "SELECT * FROM 总线台 WHERE 总线键='板甲:I2C1'"
    ).fetchone()
    assert 旧台["占用态"] == "占用" and 旧台["持有租约"] == 旧租约号
    旧租 = c.execute("SELECT * FROM 租约簿 WHERE 租约号=?", (旧租约号,)).fetchone()
    assert 旧租["态"] == "有效"
    p = c.execute(
        "SELECT 总线键 FROM 外设册 WHERE 外设号='外设传感'"
    ).fetchone()
    assert p["总线键"] == "板甲:I2C1"
    assert 外设迁线闸.迁线核(c)["核对位"] is True
    
    assert 关会话(c, s["会话号"])["态"] == "关"
    c.close()


def test_剪证后再迁读双线整拒():
    c = 连接()
    演示复位(c)
    s = 开会话(c, "外设串口屏")
    r = 外设迁线闸.迁线(c, "外设串口屏", "板甲:SPI0")
    剪 = 外设迁线闸.剪证(c, r["证据号"])
    assert 剪["核对位"] is False
    assert any("双线占用" in x for x in 剪["问题"])
    
    try:
        外设迁线闸.迁线(c, "外设串口屏", "板甲:UART0")
        assert False
    except 外设迁线闸.迁线异常 as e:
        assert "整拒" in str(e)
    p = c.execute(
        "SELECT 总线键 FROM 外设册 WHERE 外设号='外设串口屏'"
    ).fetchone()
    assert p["总线键"] == "板甲:SPI0"
    
    关会话(c, s["会话号"])
    核 = 外设迁线闸.迁线核(c)
    assert 核["核对位"] is True
    assert 核["双线占用"] == []
    c.close()


def test_半截闸期间开写同窗失败闭():
    c = 连接()
    演示复位(c)
    开会话(c, "外设闪存")
    try:
        外设迁线闸.迁线(c, "外设闪存", "板甲:I2C1", 断点="证落键未改")
    except 外设迁线闸.迁线异常:
        pass
    
    try:
        开会话(c, "外设传感")
        assert False
    except Exception as e:
        assert "只许一笔" in str(e)
    外设迁线闸.拉起(c)
    
    assert 开会话(c, "外设传感")["态"] == "开"
    c.close()


def test_启动拉起半截闸():
    with TestClient(app) as client:
        
        c = 连接()
        演示复位(c)
        开会话(c, "外设闪存")
        try:
            外设迁线闸.迁线(c, "外设闪存", "板甲:I2C1", 断点="证落键未改")
        except 外设迁线闸.迁线异常:
            pass
        c.close()
        
        with TestClient(app) as client2:
            v = client2.get("/总线验").json()
            assert v["核对位"] is True
            assert v["迁线错码"] == ""
            p = client2.get("/外设册").json()
            闪存 = next(x for x in p if x["外设号"] == "外设闪存")
            assert 闪存["总线键"] == "板甲:SPI0"


def test_错码与核对位同屏():
    c = 连接()
    演示复位(c)
    开会话(c, "外设闪存")
    try:
        外设迁线闸.迁线(c, "外设闪存", "板甲:I2C1", 断点="证落键未改")
    except 外设迁线闸.迁线异常:
        pass
    核 = 外设迁线闸.迁线核(c)
    assert 核["核对位"] is False
    assert 核["迁线错码"] == 错码_半截
    c.close()
