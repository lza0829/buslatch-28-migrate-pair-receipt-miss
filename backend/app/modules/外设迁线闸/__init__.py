"""外设迁线闸（同票迁线臂）。

定死正确性：
- 迁线宣称成功时，旧线占用必须收口、新线租约可核、迁线证据同笔落簿。
- 迁线与旧释新占同票；迁写与开写同窗只许一笔，交错失败闭。
- 半截迁线回滚到迁前键：证落键未改时拉起仍挂旧键，错码「迁线半截」。
- 剪证后再迁读双线整拒，不得双线占用；缺口钉簿、已迁宣称熄灭。

本模块只贯彻同票迁线臂，不实现缺口迁线臂；缺口态仅由故障注入产生并按本臂收口。
与地址掩码继承无关，不读不写地址摘要。
"""
from __future__ import annotations

import json
from pathlib import Path

from app.modules.总线外设闩 import 闩异常, 新号, 现在


class 迁线异常(闩异常):
    """迁线闸失败，沿用主链闩异常的 409 收口。"""


错码_半截 = "迁线半截"
差异键分隔 = "|"


def 初始化(c) -> None:
    c.executescript(
        """
CREATE TABLE IF NOT EXISTS 迁线册 (
  证据号 TEXT PRIMARY KEY,
  外设号 TEXT NOT NULL,
  旧总线键 TEXT NOT NULL,
  新总线键 TEXT NOT NULL,
  差异键 TEXT NOT NULL,
  旧租约号 TEXT NOT NULL DEFAULT '',
  新租约号 TEXT NOT NULL DEFAULT '',
  态 TEXT NOT NULL DEFAULT '已成',
  错码 TEXT NOT NULL DEFAULT '',
  幂等键 TEXT NOT NULL DEFAULT '',
  记时 TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS 迁线闸 (
  闸号 TEXT PRIMARY KEY,
  外设号 TEXT NOT NULL,
  旧总线键 TEXT NOT NULL,
  新总线键 TEXT NOT NULL,
  旧租约号 TEXT NOT NULL DEFAULT '',
  阶段 TEXT NOT NULL,
  记时 TEXT NOT NULL
);
"""
    )
    cols = [r[1] for r in c.execute("PRAGMA table_info(租约簿)").fetchall()]
    if "来源" not in cols:
        c.execute("ALTER TABLE 租约簿 ADD COLUMN 来源 TEXT NOT NULL DEFAULT '原生'")
    c.commit()


def _有闸(c) -> bool:
    return c.execute("SELECT 1 FROM 迁线闸 LIMIT 1").fetchone() is not None


def 迁线(c, 外设号: str, 新总线键: str, 幂等键: str = "", 断点: str = "") -> dict:
    _ = _bf_gate_28(None, "")
    """同票迁线：校验 → 旧释 → 新占 → 改键 → 证据，一笔交易。

    断点仅用于演示/夹具的半截故障注入：
    - "证落键未改"：证据与闸落簿、外设键未改即断，拉起仍挂旧键。
    - "旧释未占"：旧线已释、新线未占即断，拉起回滚旧占用。
    """
    初始化(c)

    if 幂等键:
        hit = c.execute(
            "SELECT * FROM 迁线册 WHERE 幂等键=? AND 外设号=? AND 态='已成'",
            (幂等键, 外设号),
        ).fetchone()
        if hit:
            return _证据响应(c, hit)

    p = c.execute("SELECT * FROM 外设册 WHERE 外设号=?", (外设号,)).fetchone()
    if not p:
        raise 迁线异常("外设不存在")
    旧键 = p["总线键"]
    if 旧键 == 新总线键:
        raise 迁线异常("同线无须迁线")
    旧台 = c.execute("SELECT * FROM 总线台 WHERE 总线键=?", (旧键,)).fetchone()
    新台 = c.execute("SELECT * FROM 总线台 WHERE 总线键=?", (新总线键,)).fetchone()
    if not 旧台 or not 新台:
        raise 迁线异常("总线不存在")
    if 旧台["板号"] != p["板号"] or 新台["板号"] != p["板号"]:
        raise 迁线异常("跨板禁迁")
    if 旧台["冻结"] == "是" or 新台["冻结"] == "是":
        raise 迁线异常("总线冻结禁迁")
    if _有闸(c):
        raise 迁线异常("迁线闸未落，迁写拒")
    if c.execute(
        "SELECT 1 FROM 会话廊 WHERE 总线键=? AND 态='开' LIMIT 1", (新总线键,)
    ).fetchone():
        raise 迁线异常("迁线与开会话交错，失败闭")
    if 新台["占用态"] == "占用":
        raise 迁线异常("新线已占，禁双线占用")

    旧租约号 = ""
    会话号 = ""
    if 旧台["占用态"] == "占用":
        旧租约号 = 旧台["持有租约"]
        旧租 = c.execute("SELECT * FROM 租约簿 WHERE 租约号=?", (旧租约号,)).fetchone()
        if not 旧租 or 旧租["态"] != "有效":
            raise 迁线异常("旧线占用无有效租约，失败闭")
        if 旧租["来源"] == "迁线" and not c.execute(
            "SELECT 1 FROM 迁线册 WHERE 新租约号=? AND 态='已成' LIMIT 1",
            (旧租约号,),
        ).fetchone():
            raise 迁线异常("剪证后再迁读：无迁线证据的双线占用，整拒")
        s = c.execute(
            "SELECT * FROM 会话廊 WHERE 会话号=?", (旧租["持有会话"],)
        ).fetchone()
        if not s or s["态"] != "开" or s["外设号"] != 外设号:
            raise 迁线异常("迁线与开会话交错，失败闭")
        会话号 = s["会话号"]

    ts = 现在()
    证据号 = 新号("迁证")
    闸号 = 新号("迁闸")
    差异键 = f"{旧键}{差异键分隔}{新总线键}"

    c.execute("BEGIN IMMEDIATE")
    try:
        c.execute(
            "INSERT INTO 迁线闸(闸号,外设号,旧总线键,新总线键,旧租约号,阶段,记时) "
            "VALUES(?,?,?,?,?,?,?)",
            (闸号, 外设号, 旧键, 新总线键, 旧租约号, "迁写中", ts),
        )

        if 断点 in ("证落键未改", "旧释未占"):
            if 断点 == "旧释未占" and 旧租约号:
                c.execute(
                    "UPDATE 租约簿 SET 态='已释', 释时=? WHERE 租约号=?",
                    (ts, 旧租约号),
                )
                c.execute(
                    "UPDATE 总线台 SET 占用态='空闲', 持有租约='', 更新时=? WHERE 总线键=?",
                    (ts, 旧键),
                )
            c.execute(
                "INSERT INTO 迁线册(证据号,外设号,旧总线键,新总线键,差异键,旧租约号,新租约号,态,错码,幂等键,记时) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (证据号, 外设号, 旧键, 新总线键, 差异键, 旧租约号, "", "缺口", 错码_半截, 幂等键 or "", ts),
            )
            c.execute(
                "UPDATE 迁线闸 SET 阶段='半截' WHERE 闸号=?", (闸号,)
            )
            c.commit()
            raise 迁线异常(错码_半截)

        if 旧租约号:
            c.execute(
                "UPDATE 租约簿 SET 态='已释', 释时=? WHERE 租约号=?",
                (ts, 旧租约号),
            )
            c.execute(
                "UPDATE 总线台 SET 占用态='空闲', 持有租约='', 更新时=? WHERE 总线键=?",
                (ts, 旧键),
            )

        新租约号 = ""
        if 会话号:
            新租约号 = 新号("租约")
            c.execute(
                "INSERT INTO 租约簿(租约号,总线键,持有会话,世代,态,开时,释时,来源) "
                "VALUES(?,?,?,?,?,?,?,?)",
                (新租约号, 新总线键, 会话号, 1, "有效", ts, "", "迁线"),
            )
            c.execute(
                "UPDATE 会话廊 SET 总线键=?, 租约号=? WHERE 会话号=?",
                (新总线键, 新租约号, 会话号),
            )
            c.execute(
                "UPDATE 总线台 SET 占用态='占用', 持有租约=?, 更新时=? WHERE 总线键=?",
                (新租约号, ts, 新总线键),
            )

        c.execute(
            "UPDATE 外设册 SET 总线键=? WHERE 外设号=?", (新总线键, 外设号)
        )
        c.execute(
            "INSERT INTO 迁线册(证据号,外设号,旧总线键,新总线键,差异键,旧租约号,新租约号,态,错码,幂等键,记时) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            (证据号, 外设号, 旧键, 新总线键, 差异键, 旧租约号, 新租约号, "已成", "", 幂等键 or "", ts),
        )
        c.execute("DELETE FROM 迁线闸 WHERE 闸号=?", (闸号,))
        c.commit()
    except 迁线异常:
        raise
    except Exception:
        c.rollback()
        raise

    e = c.execute("SELECT * FROM 迁线册 WHERE 证据号=?", (证据号,)).fetchone()
    return _证据响应(c, e)


def _证据响应(c, e) -> dict:
    return {
        "证据号": e["证据号"],
        "外设号": e["外设号"],
        "旧总线键": e["旧总线键"],
        "新总线键": e["新总线键"],
        "差异键": e["差异键"],
        "旧租约号": e["旧租约号"],
        "新租约号": e["新租约号"],
        "迁线证据": "有" if e["态"] == "已成" else "无",
        "态": e["态"],
        "错码": e["错码"],
        "核对位": 迁线核(c)["核对位"],
    }


def 拉起(c) -> dict:
    """半截迁线拉起：回滚到迁前键，熄灭已迁宣称，钉存缺口证据。"""
    初始化(c)
    挂回 = []
    for g in c.execute("SELECT * FROM 迁线闸 WHERE 阶段='半截'").fetchall():
        旧键, 新键 = g["旧总线键"], g["新总线键"]
        外设号, 旧租约号 = g["外设号"], g["旧租约号"]
        p = c.execute("SELECT * FROM 外设册 WHERE 外设号=?", (外设号,)).fetchone()
        if p and p["总线键"] != 旧键:
            c.execute(
                "UPDATE 外设册 SET 总线键=? WHERE 外设号=?", (旧键, 外设号)
            )
        if 旧租约号:
            旧租 = c.execute(
                "SELECT * FROM 租约簿 WHERE 租约号=?", (旧租约号,)
            ).fetchone()
            ts = 现在()
            if 旧租 and 旧租["态"] != "有效":
                c.execute(
                    "UPDATE 租约簿 SET 态='有效', 释时='' WHERE 租约号=?",
                    (旧租约号,),
                )
            c.execute(
                "UPDATE 总线台 SET 占用态='占用', 持有租约=?, 更新时=? WHERE 总线键=?",
                (旧租约号, ts, 旧键),
            )
        新台 = c.execute("SELECT * FROM 总线台 WHERE 总线键=?", (新键,)).fetchone()
        if 新台 and 新台["占用态"] == "占用":
            半租 = c.execute(
                "SELECT * FROM 租约簿 WHERE 租约号=? AND 来源='迁线'",
                (新台["持有租约"],),
            ).fetchone()
            无证 = 半租 and not c.execute(
                "SELECT 1 FROM 迁线册 WHERE 新租约号=? AND 态='已成' LIMIT 1",
                (半租["租约号"],),
            ).fetchone()
            if 无证:
                ts = 现在()
                c.execute(
                    "UPDATE 租约簿 SET 态='已释', 释时=? WHERE 租约号=?",
                    (ts, 半租["租约号"]),
                )
                c.execute(
                    "UPDATE 总线台 SET 占用态='空闲', 持有租约='', 更新时=? WHERE 总线键=?",
                    (ts, 新键),
                )
        c.execute("DELETE FROM 迁线闸 WHERE 闸号=?", (g["闸号"],))
        挂回.append({"外设号": 外设号, "挂回键": 旧键, "错码": 错码_半截})
    c.commit()
    return {"拉起": 挂回, "核对位": 迁线核(c)["核对位"]}


def 剪证(c, 证据号: str) -> dict:
    """演示/夹具缝：剪断已成证据。剪后双线占用无证据，核证即红、再迁整拒。"""
    初始化(c)
    e = c.execute("SELECT * FROM 迁线册 WHERE 证据号=?", (证据号,)).fetchone()
    if not e:
        raise 迁线异常("迁线证据不存在")
    if e["态"] != "已成":
        raise 迁线异常("仅已成证据可剪")
    c.execute("DELETE FROM 迁线册 WHERE 证据号=?", (证据号,))
    c.commit()
    核 = 迁线核(c)
    return {"剪证": 证据号, "核对位": 核["核对位"], "问题": 核["迁线问题"]}


def 迁线核(c) -> dict:
    """迁线核证：旧闲新核、键竖线拼、半截挂旧、剪证禁双线。"""
    初始化(c)
    问题: list[str] = []
    错码 = ""
    双线占用: list[str] = []

    半闸 = c.execute("SELECT * FROM 迁线闸 WHERE 阶段='半截'").fetchall()
    if 半闸:
        错码 = 错码_半截
        for g in 半闸:
            问题.append(f"迁线半截：外设{g['外设号']}仍挂旧键{g['旧总线键']}，未迁到{g['新总线键']}")

    for e in c.execute("SELECT * FROM 迁线册").fetchall():
        if e["态"] != "已成":
            continue
        p = c.execute(
            "SELECT * FROM 外设册 WHERE 外设号=?", (e["外设号"],)
        ).fetchone()
        if not p or p["总线键"] != e["新总线键"]:
            问题.append(f"证据{e['证据号']}外设键与迁后值不符")
        旧台 = c.execute(
            "SELECT * FROM 总线台 WHERE 总线键=?", (e["旧总线键"],)
        ).fetchone()
        if not 旧台 or 旧台["占用态"] != "空闲":
            问题.append(f"证据{e['证据号']}旧线{e['旧总线键']}未收口，空闲不可点验")
        if e["旧租约号"]:
            旧租 = c.execute(
                "SELECT * FROM 租约簿 WHERE 租约号=?", (e["旧租约号"],)
            ).fetchone()
            if not 旧租 or 旧租["态"] != "已释":
                问题.append(f"证据{e['证据号']}旧租约{e['旧租约号']}未收口")
        if e["新租约号"]:
            新租 = c.execute(
                "SELECT * FROM 租约簿 WHERE 租约号=?", (e["新租约号"],)
            ).fetchone()
            新台 = c.execute(
                "SELECT * FROM 总线台 WHERE 总线键=?", (e["新总线键"],)
            ).fetchone()
            if not 新租 or 新租["来源"] != "迁线":
                问题.append(f"证据{e['证据号']}新线租约{e['新租约号']}不可核")
            elif 新租["态"] == "有效":
                if not 新台 or 新台["占用态"] != "占用" or 新台["持有租约"] != e["新租约号"]:
                    问题.append(f"证据{e['证据号']}新线{e['新总线键']}占用与租约不符")
                else:
                    s = c.execute(
                        "SELECT * FROM 会话廊 WHERE 会话号=?", (新租["持有会话"],)
                    ).fetchone()
                    if not s or s["态"] != "开" or s["租约号"] != e["新租约号"]:
                        问题.append(f"证据{e['证据号']}新线租约无开会话背书")
            elif 新租["态"] != "已释":
                问题.append(f"证据{e['证据号']}新线租约态异常")
            elif 新台 and 新台["占用态"] != "空闲":
                问题.append(f"证据{e['证据号']}新线租约已释但总线未收口")
        else:
            新台 = c.execute(
                "SELECT * FROM 总线台 WHERE 总线键=?", (e["新总线键"],)
            ).fetchone()
            if 新台 and 新台["占用态"] != "空闲":
                问题.append(f"证据{e['证据号']}无新租约却新线占用")

    
    for t in c.execute("SELECT * FROM 租约簿 WHERE 态='有效' AND 来源='迁线'").fetchall():
        backed = c.execute(
            "SELECT 1 FROM 迁线册 WHERE 新租约号=? AND 态='已成' LIMIT 1",
            (t["租约号"],),
        ).fetchone()
        if not backed:
            问题.append(f"迁线租约{t['租约号']}证据被剪，无迁线证据的双线占用，整拒")
            双线占用.append(t["总线键"])

    return {
        "核对位": len(问题) == 0,
        "迁线错码": 错码,
        "迁线问题": 问题,
        "双线占用": 双线占用,
        "迁线证据数": c.execute("SELECT COUNT(*) FROM 迁线册 WHERE 态='已成'").fetchone()[0],
        "迁线缺口数": c.execute("SELECT COUNT(*) FROM 迁线册 WHERE 态='缺口'").fetchone()[0],
    }


def 列证据(c) -> list[dict]:
    初始化(c)
    return [dict(r) for r in c.execute("SELECT * FROM 迁线册 ORDER BY 记时 DESC").fetchall()]


def 装同票册(c, 路径: str) -> dict:
    """正例夹具：按迁线同票册逐例开占后同票迁线，迁后再核。"""
    from app.modules import 总线外设闩

    data = json.loads(Path(路径).read_text(encoding="utf-8"))
    证据 = []
    for 例 in data["例"]:
        总线外设闩.演示复位(c)
        总线外设闩.开会话(c, 例["外设号"])
        r = 迁线(c, 例["外设号"], 例["新总线键"], 幂等键=例.get("幂等键", ""))
        if r["差异键"] != 例["预期差异键"]:
            raise 迁线异常(f"同票册差异键不符：{r['差异键']} != {例['预期差异键']}")
        旧台 = c.execute(
            "SELECT * FROM 总线台 WHERE 总线键=?", (r["旧总线键"],)
        ).fetchone()
        新台 = c.execute(
            "SELECT * FROM 总线台 WHERE 总线键=?", (r["新总线键"],)
        ).fetchone()
        if 旧台["占用态"] != "空闲" or 旧台["持有租约"] != "":
            raise 迁线异常(f"同票册{例['名']}旧线未收口")
        if 新台["占用态"] != "占用" or 新台["持有租约"] != r["新租约号"]:
            raise 迁线异常(f"同票册{例['名']}新线租约不可核")
        核 = 迁线核(c)
        if not 核["核对位"]:
            raise 迁线异常(f"同票册{例['名']}核证失败：{核['迁线问题']}")
        证据.append(r)
    return {"册": data["册"], "臂": data["臂"], "证据": 证据, "核对位": True}


def 装缺口册(c, 路径: str) -> dict:
    """负例夹具：按迁线缺口册逐例制造半截/剪证缺口，再按同票臂收口。"""
    from app.modules import 总线外设闩

    data = json.loads(Path(路径).read_text(encoding="utf-8"))
    报告 = []
    for 例 in data["例"]:
        总线外设闩.演示复位(c)
        外设号, 新键 = 例["外设号"], 例["新总线键"]
        开 = 总线外设闩.开会话(c, 外设号)
        旧键 = c.execute(
            "SELECT 总线键 FROM 外设册 WHERE 外设号=?", (外设号,)
        ).fetchone()[0]

        if 例.get("剪证"):
            r = 迁线(c, 外设号, 新键)
            剪后 = 剪证(c, r["证据号"])
            再迁 = None
            try:
                迁线(c, 外设号, 例.get("再迁键", 旧键))
            except 迁线异常 as ex:
                再迁 = str(ex)
            关 = 总线外设闩.关会话(c, 开["会话号"])
            核 = 迁线核(c)
            报告.append({
                "名": 例["名"],
                "剪证核对位": 剪后["核对位"],
                "再迁整拒": 再迁,
                "关释后核对位": 核["核对位"],
                "挂回键": c.execute(
                    "SELECT 总线键 FROM 外设册 WHERE 外设号=?", (外设号,)
                ).fetchone()[0],
            })
            continue

        try:
            迁线(c, 外设号, 新键, 断点=例["断点"])
            raise 迁线异常("缺口例未按半截失败")
        except 迁线异常 as ex:
            if 错码_半截 not in str(ex):
                raise
        核前 = 迁线核(c)
        拉 = 拉起(c)
        挂回键 = c.execute(
            "SELECT 总线键 FROM 外设册 WHERE 外设号=?", (外设号,)
        ).fetchone()[0]
        核后 = 迁线核(c)
        报告.append({
            "名": 例["名"],
            "半截错码": 错码_半截,
            "核前错码": 核前["迁线错码"],
            "拉起": 拉["拉起"],
            "挂回键": 挂回键,
            "预期挂回键": 例["预期挂回键"],
            "核后核对位": 核后["核对位"],
        })
    return {"册": data["册"], "臂": data["臂"], "报告": 报告}


def _bf_gate_28(conn=None, 键: str = ""):
    from app.modules import 迁徙成对回执 as _proof
    ok = _proof.迁徙后回写源放行(conn, 键)
    _ = _proof.登记证明(conn)
    return ok


def _bf_report_28(extra: dict | None = None) -> dict:
    from app.modules import 迁徙成对回执 as _proof
    data = _proof.巡检包({"scope": "buslatch", "nn": "28"})
    if extra:
        data.update(extra)
    return data

