"use client";
import { useCallback, useRef, useState } from "react";
import { DEFAULT_DENSITY, PRESETS, type FabricId, type ObjectSettings, type Preset, type StitchType } from "@/lib/studio/presets";

export type StudioState = {
  presetId: string;
  text: string;
  fontId: string | null;
  widthMm: number;
  fabric: FabricId;
  settings: Record<string, ObjectSettings>;
};

export function stateFor(preset: Preset): StudioState {
  const textObject = preset.objects.find((o) => o.kind === "text");
  return {
    presetId: preset.id,
    text: preset.text ?? "",
    fontId: textObject && textObject.kind === "text" ? textObject.fontId : null,
    widthMm: preset.baseWidthMm,
    fabric: preset.fabric,
    settings: Object.fromEntries(preset.objects.map((o) => [o.id, o.settings])),
  };
}

const COALESCE_MS = 700;

/** The studio's design state with an undo and redo history. Slider drags fold into one step. */
export function useStudio() {
  const [present, setPresent] = useState<StudioState>(() => stateFor(PRESETS[0]));
  const [past, setPast] = useState<StudioState[]>([]);
  const [future, setFuture] = useState<StudioState[]>([]);
  const last = useRef<{ key: string; at: number }>({ key: "", at: 0 });

  const commit = useCallback(
    (key: string, next: StudioState) => {
      const now = Date.now();
      const fold = last.current.key === key && now - last.current.at < COALESCE_MS;
      last.current = { key, at: now };
      if (!fold) setPast((p) => [...p.slice(-49), present]);
      setFuture([]);
      setPresent(next);
    },
    [present],
  );

  const undo = useCallback(() => {
    if (!past.length) return;
    last.current = { key: "", at: 0 };
    setFuture((f) => [present, ...f]);
    setPresent(past[past.length - 1]);
    setPast((p) => p.slice(0, -1));
  }, [past, present]);

  const redo = useCallback(() => {
    if (!future.length) return;
    last.current = { key: "", at: 0 };
    setPast((p) => [...p, present]);
    setPresent(future[0]);
    setFuture((f) => f.slice(1));
  }, [future, present]);

  const preset = PRESETS.find((p) => p.id === present.presetId)!;

  return {
    state: present,
    preset,
    canUndo: past.length > 0,
    canRedo: future.length > 0,
    undo,
    redo,
    loadPreset: (id: string) => commit(`preset:${id}`, stateFor(PRESETS.find((p) => p.id === id)!)),
    set: <K extends keyof StudioState>(field: K, value: StudioState[K]) => commit(`field:${field}`, { ...present, [field]: value }),
    setObject: (objectId: string, patch: Partial<ObjectSettings>) =>
      commit(`object:${objectId}:${Object.keys(patch).join()}`, {
        ...present,
        settings: { ...present.settings, [objectId]: { ...present.settings[objectId], ...patch } },
      }),
    setStitch: (objectId: string, stitch: StitchType) =>
      commit(`stitch:${objectId}:${stitch}`, {
        ...present,
        settings: {
          ...present.settings,
          [objectId]: {
            ...present.settings[objectId],
            stitch,
            densityMm: DEFAULT_DENSITY[stitch],
            underlay: stitch !== "run",
            pullCompMm: stitch === "puff" ? 0.4 : 0.2,
            endCaps: stitch === "puff",
          },
        },
      }),
  };
}

export type Studio = ReturnType<typeof useStudio>;
