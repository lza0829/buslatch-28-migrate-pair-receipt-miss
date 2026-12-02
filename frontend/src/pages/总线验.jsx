import React, { useEffect, useState } from "react";
import { 取 } from "../api.js";

export default function 总线验() {
  const [v, setV] = useState(null);
  const reload = () => 取("/总线验").then(setV);
  useEffect(() => { reload(); }, []);
  return (
    <div>
      <h1 className="题">总线验</h1>
      <p className="述">占用态、开会话、有效租约三方同票。核对位失败则列问题。</p>
      <div className="行"><button className="次" onClick={reload}>重新核证</button></div>
      {v && (
        <>
          <p className={v.核对位 ? "通" : "断"}>{v.核对位 ? "核对位通过" : "核对位失败"}</p>
          {v.迁线错码 && (
            <p className="断">迁线半截错码：{v.迁线错码}（半截迁线拉起仍挂旧键）</p>
          )}
          {!!v.双线占用?.length && (
            <p className="断">无证据双线占用：{v.双线占用.join("、")}（剪证后整拒）</p>
          )}
          <div className="格">
            <div className="格项"><b>{v.占用总线数}</b><span>占用总线数</span></div>
            <div className="格项"><b>{v.开会话数}</b><span>开会话数</span></div>
            <div className="格项"><b>{v.有效租约数}</b><span>有效租约数</span></div>
            <div className="格项"><b>{v.迁线证据数 ?? 0}</b><span>迁线证据数</span></div>
            <div className="格项"><b>{v.迁线缺口数 ?? 0}</b><span>迁线缺口数</span></div>
          </div>
          {!!v.问题?.length && <pre className="码">{v.问题.join("\n")}</pre>}
        </>
      )}
    </div>
  );
}
