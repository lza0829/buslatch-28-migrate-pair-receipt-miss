import React, { useEffect, useState } from "react";
import { 取 } from "../api.js";
import Table from "../Table.jsx";

export default function 外设册() {
  const [rows, setRows] = useState([]);
  useEffect(() => { 取("/外设册").then(setRows); }, []);
  return (
    <div>
      <h1 className="题">外设册</h1>
      <p className="述">外设挂接总线键与地址摘要。总线键为只读展示，迁线后值由「迁线湾」同票改键，本页不直接写。</p>
      <Table rows={rows} />
    </div>
  );
}
