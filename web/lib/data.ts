// Lectura de los JSON en build time. Usa data/export/ si existe y si no data/sample/export/.
import fs from "node:fs";
import path from "node:path";
import type { Detail, IndexData, Meta, NewsData, TrackRecord } from "./types";

const root = path.resolve(process.cwd(), "..", "data");
const real = path.join(root, "export");
const dir = fs.existsSync(path.join(real, "meta.json")) ? real : path.join(root, "sample", "export");

function read<T>(file: string): T {
  return JSON.parse(fs.readFileSync(path.join(dir, file), "utf8")) as T;
}

export const getMeta = () => read<Meta>("meta.json");
export const getIndex = () => read<IndexData>("index.json");
export const getTrackRecord = () => read<TrackRecord>("track_record.json");
export const getDetail = (id: string) => read<Detail>(`commodity/${id}.json`);
export const allIds = () => getIndex().groups.flatMap((g) => g.markets.map((m) => m.id));

/** Titulares: contexto externo. Tolera exports anteriores sin news.json. */
export function getNews(): NewsData {
  try {
    return read<NewsData>("news.json");
  } catch {
    return { status: "unavailable", items: [] };
  }
}
