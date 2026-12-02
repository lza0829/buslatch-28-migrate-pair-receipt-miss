import React, { useEffect, useState } from "react";
import { 取, 递 } from "../api.js";
import Table from "../Table.jsx";

export default function 迁线湾() {
  const [证据, set证据] = useState([]);
  const [核, set核] = useState(null);
  const [外设号, set外设号] = useState("外设闪存");
  const [新键, set新键] = useState("板甲:I2C1");
  const [err, setErr] = useState("");
  const [ok, setOk] = useState("");
  const reload = () => {
    取("/迁线册").then(set证据);
    取("/迁线核").then(set核);
  };
  useEffect(() => { reload(); }, []);
  const 跑 = (fn, 标签) => {
    setErr(""); setOk("");
    fn()
      .then((r) => { setOk(`${标签}：` + JSON.stringify(r).slice(0, 220)); reload(); })
      .catch((e) => { setErr(String(e.message || e)); reload(); });
  };
  return (
    <div>
      <h1 className="题">迁线湾</h1>
      <p className="述">
        同票迁线臂：迁线与旧释、新占、证据同笔。差异键为旧键竖线新键；
        迁成旧线空闲、新线租约可核。半截回滚到迁前键，错码「迁线半截」。
      </p>
      {err && <pre className="码" style={{ color: "#ff8a8a" }}>{err}</pre>}
      {ok && <pre className="码" style={{ color: "#8ce99a" }}>{ok}</pre>}
      <div className="行">
        <input value={外设号} onChange={(e) => set外设号(e.target.value)}
          style={{ background: "#0d1b26", color: "#d8e8ef", border: "1px solid #1c3342", padding: "0.45rem 0.6rem" }} />
        <input value={新键} onChange={(e) => set新键(e.target.value)}
          style={{ background: "#0d1b26", color: "#d8e8ef", border: "1px solid #1c3342", padding: "0.45rem 0.6rem" }} />
        <button className="主钮" onClick={() => 跑(() => 递("/外设迁线/迁", { 外设号, 新总线键: 新键 }), "同票迁线")}>同票迁线</button>
        <button className="次" onClick={() => 跑(() => 递("/外设迁线/迁", { 外设号, 新总线键: 新键, 断点: "证落键未改" }), "半截·证落键未改")}>半截·证落键未改</button>
        <button className="次" onClick={() => 跑(() => 递("/外设迁线/迁", { 外设号, 新总线键: 新键, 断点: "旧释未占" }), "半截·旧释未占")}>半截·旧释未占</button>
        <button className="次" onClick={() => 跑(() => 递("/外设迁线/拉起", {}), "半截拉起")}>半截拉起</button>
      </div>
      <div className="行">
        <button className="次" onClick={() => 跑(() => 递("/演示/迁线同票册", {}), "迁线同票册正例")}>迁线同票册（正例）</button>
        <button className="次" onClick={() => 跑(() => 递("/演示/迁线缺口册", {}), "迁线缺口册负例收口")}>迁线缺口册（负例收口）</button>
        <button className="次" onClick={reload}>刷新</button>
      </div>
      {核 && (
        <p className={核.核对位 ? "通" : "断"}>
          核对位：{核.核对位 ? "通过" : "失败"}
          {核.迁线错码 && `　错码：${核.迁线错码}`}
          {!!核.双线占用?.length && `　双线占用：${核.双线占用.join("、")}`}
          {`　证据 ${核.迁线证据数}　缺口 ${核.迁线缺口数}`}
        </p>
      )}
      <h2 className="题" style={{ fontSize: "1.05rem" }}>迁线册（证据簿）</h2>
      <Table rows={证据} />
      <div className="行" style={{ marginTop: "0.8rem" }}>
        {证据.filter((r) => r.态 === "已成").map((r) => (
          <button key={r.证据号} className="次"
            onClick={() => 跑(() => 递("/外设迁线/剪证", { 证据号: r.证据号 }), `剪证 ${r.证据号}`)}>
            剪证 {r.证据号}
          </button>
        ))}
      </div>
    </div>
  );
}
