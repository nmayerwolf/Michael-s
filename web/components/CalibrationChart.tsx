"use client";
import { useMemo, useState } from "react";
import { Chart } from "./Chart";
import { calibrationOption } from "./chartOptions";
import { HORIZON_LABEL } from "@/lib/format";
import type { HorizonKey, TrackRecord } from "@/lib/types";

export function CalibrationChart({ data }: { data: TrackRecord["calibration"] }) {
  const [h, setH] = useState<HorizonKey>("3M");
  const opt = useMemo(() => calibrationOption(data[h]), [data, h]);
  return (
    <>
      <div className="tabs" role="group" aria-label="Horizon" style={{ marginTop: 0 }}>
        {(["1W", "3M"] as const).map((k) => (
          <button key={k} type="button" aria-pressed={h === k} onClick={() => setH(k)}>
            {HORIZON_LABEL[k][0].toUpperCase() + HORIZON_LABEL[k].slice(1)}
          </button>
        ))}
      </div>
      <Chart option={opt} height={280} label={`Calibration of ${HORIZON_LABEL[h]} probabilities: said versus happened`} />
    </>
  );
}
