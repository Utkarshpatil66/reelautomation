"use client";

import { useEffect, useMemo, useState } from "react";
import { Check, Eye, LoaderCircle, Plus, RotateCcw, Save, Trash2 } from "lucide-react";
import { useSubmissions } from "@/components/submission-provider";
import {
  createBrandTemplate,
  deleteBrandTemplate,
  listAvailableFonts,
  listBrandTemplates,
  patchBrandTemplate,
  previewReelTemplate,
  uploadTemplateFont,
  uploadTemplateLogo,
  uploadTemplateBadge,
} from "@/lib/api-client";
import { defaultTemplateSettings, type BrandTemplate, type FontOption, type TemplateSettings } from "@/lib/branding";

const inputClass = "h-9 w-full rounded-md border border-[#303744] bg-[#10131A] px-2.5 text-xs text-white outline-none focus:border-[#477BFF]";
const selectClass = "h-9 w-full rounded-md border border-[#303744] bg-[#10131A] px-2.5 text-xs text-white outline-none focus:border-[#477BFF]";
const cardClass = "rounded-lg border border-[#252B36] bg-[#10131A] p-4";
const positions = ["top", "upper_center", "center", "lower_center", "bottom", "custom"] as const;

export function TemplateEditor() {
  const { submissions } = useSubmissions();
  const [templates, setTemplates] = useState<BrandTemplate[]>([]);
  const [fonts, setFonts] = useState<FontOption[]>([]);
  const [selectedId, setSelectedId] = useState("");
  const [name, setName] = useState("Default Brand Template");
  const [draft, setDraft] = useState<TemplateSettings>(defaultTemplateSettings);
  const [previewReel, setPreviewReel] = useState("");
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const renderable = useMemo(() => submissions.filter((item) => item.acquisitionStatus === "Completed" && item.videoUrl), [submissions]);
  const selected = templates.find((template) => template.id === selectedId) ?? null;

  useEffect(() => {
    let active = true;
    void Promise.all([listBrandTemplates(), listAvailableFonts()]).then(([records, available]) => {
      if (!active) return;
      setTemplates(records);
      setFonts(available);
      const template = records.find((record) => record.is_default) ?? records[0];
      if (template) {
        setSelectedId(template.id);
        setName(template.name);
        setDraft({ branding_settings: template.branding_settings, original_header_settings: template.original_header_settings, headline_settings: template.headline_settings, logo_settings: template.logo_settings, username_settings: template.username_settings, video_settings: template.video_settings });
      }
    }).catch((reason: unknown) => { if (active) setError(reason instanceof Error ? reason.message : "Could not load templates."); });
    return () => { active = false; };
  }, []);

  useEffect(() => () => { if (previewUrl) URL.revokeObjectURL(previewUrl); }, [previewUrl]);

  function updateGroup<K extends keyof TemplateSettings>(key: K, values: Partial<TemplateSettings[K]>) {
    setDraft((current) => ({ ...current, [key]: { ...current[key], ...values } }));
  }

  function chooseTemplate(id: string) {
    const template = templates.find((item) => item.id === id);
    setSelectedId(id);
    if (template) {
      setName(template.name);
      setDraft({ branding_settings: template.branding_settings, original_header_settings: template.original_header_settings, headline_settings: template.headline_settings, logo_settings: template.logo_settings, username_settings: template.username_settings, video_settings: template.video_settings });
    }
    setNotice("");
    setError("");
  }

  async function save() {
    if (!selected) return;
    setBusy(true); setError(""); setNotice("");
    try {
      const saved = await patchBrandTemplate(selected.id, { name, ...draft });
      setTemplates((current) => current.map((item) => item.id === saved.id ? saved : saved.is_default ? { ...item, is_default: false } : item));
      setDraft({ branding_settings: saved.branding_settings, original_header_settings: saved.original_header_settings, headline_settings: saved.headline_settings, logo_settings: saved.logo_settings, username_settings: saved.username_settings, video_settings: saved.video_settings });
      setNotice("Template saved.");
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Could not save the template."); }
    finally { setBusy(false); }
  }

  async function create() {
    setBusy(true); setError("");
    try {
      const defaultFont = fonts.find((font) => font.family.toLowerCase() === "arial")?.family ?? fonts[0]?.family ?? "";
      const fresh = structuredClone(defaultTemplateSettings);
      fresh.headline_settings.font_family = defaultFont;
      fresh.username_settings.font_family = defaultFont;
      const created = await createBrandTemplate({ name: `Brand Template ${templates.length + 1}`, ...fresh });
      setTemplates((current) => [...current, created]);
      chooseTemplate(created.id);
      setName(created.name);
      setDraft({ branding_settings: created.branding_settings, original_header_settings: created.original_header_settings, headline_settings: created.headline_settings, logo_settings: created.logo_settings, username_settings: created.username_settings, video_settings: created.video_settings });
      setNotice("Template created.");
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Could not create a template."); }
    finally { setBusy(false); }
  }

  async function reset() {
    const font = fonts.find((item) => item.family === draft.headline_settings.font_family)?.family ?? fonts[0]?.family ?? "";
    const fresh = structuredClone(defaultTemplateSettings);
    fresh.headline_settings.font_family = font;
    fresh.username_settings.font_family = font;
    setDraft(fresh);
    setNotice("Defaults restored in the editor. Save Template to apply them.");
  }

  async function uploadLogo(file?: File) {
    if (!file || !selected) return;
    setBusy(true); setError("");
    try {
      const updated = await uploadTemplateLogo(selected.id, file);
      updateGroup("branding_settings", updated.branding_settings);
      updateGroup("logo_settings", updated.logo_settings);
      setTemplates((current) => current.map((item) => item.id === updated.id ? updated : item));
      setNotice("Logo uploaded.");
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Could not upload the logo."); }
    finally { setBusy(false); }
  }

  async function uploadBadge(file?: File) {
    if (!file || !selected) return;
    setBusy(true); setError("");
    try {
      const updated = await uploadTemplateBadge(selected.id, file);
      updateGroup("branding_settings", updated.branding_settings);
      setTemplates((current) => current.map((item) => item.id === updated.id ? updated : item));
      setNotice("Verified badge uploaded.");
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Could not upload the verified badge."); }
    finally { setBusy(false); }
  }

  async function uploadFont(file: File | undefined, target: "headline" | "username") {
    if (!file || !selected) return;
    setBusy(true); setError("");
    try {
      const updated = await uploadTemplateFont(selected.id, file, target);
      const group = target === "headline" ? "headline_settings" : "username_settings";
      updateGroup(group, updated[group]);
      setTemplates((current) => current.map((item) => item.id === updated.id ? updated : item));
      setNotice(`${target === "headline" ? "Headline" : "Username"} font uploaded.`);
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Could not upload the font."); }
    finally { setBusy(false); }
  }

  async function preview() {
    if (!previewReel || !selected) return;
    const reel = renderable.find((item) => item.id === previewReel);
    if (!reel) return;
    setBusy(true); setError(""); setNotice("");
    try {
      const blob = await previewReelTemplate(reel.id, selected.id, reel.selectedHeadline ?? reel.recommendedHeadline ?? "", draft, reel.highlightedPhrase ?? undefined);
      if (previewUrl) URL.revokeObjectURL(previewUrl);
      setPreviewUrl(URL.createObjectURL(blob));
      setNotice("Preview generated from a frame in the selected video.");
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Could not generate a preview."); }
    finally { setBusy(false); }
  }

  async function toggleDefault() {
    if (!selected) return;
    setBusy(true); setError("");
    try {
      const saved = await patchBrandTemplate(selected.id, { is_default: true });
      setTemplates((current) => current.map((item) => ({ ...item, is_default: item.id === saved.id })));
      setNotice("Active default template updated.");
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Could not set the default template."); }
    finally { setBusy(false); }
  }

  async function removeTemplate() {
    if (!selected || templates.length < 2) return;
    setBusy(true); setError("");
    try {
      await deleteBrandTemplate(selected.id);
      const remaining = templates.filter((item) => item.id !== selected.id);
      setTemplates(remaining);
      chooseTemplate((remaining.find((item) => item.is_default) ?? remaining[0]).id);
      setNotice("Template deleted.");
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Could not delete the template."); }
    finally { setBusy(false); }
  }

  return <section className="mt-5 rounded-xl border border-[#252B36] bg-[#151922] p-4 sm:p-6">
    <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center"><div><h3 className="text-sm font-semibold">Brand template editor</h3><p className="mt-1 text-xs text-[#9299A8]">Style headlines, add your brand assets, and preview on a real video frame.</p></div><div className="flex flex-wrap gap-2"><button disabled={busy} onClick={() => void create()} className="inline-flex h-9 items-center gap-1.5 rounded-md border border-[#303744] px-3 text-xs text-[#D8DCE5] hover:border-[#477BFF] disabled:opacity-50"><Plus size={14} />New template</button>{selected && !selected.is_default && <button disabled={busy} onClick={() => void toggleDefault()} className="h-9 rounded-md border border-[#303744] px-3 text-xs text-[#D8DCE5] hover:border-[#477BFF] disabled:opacity-50">Set as default</button>}</div></div>
    <div className="mt-4 grid gap-3 sm:grid-cols-[1fr_1fr_auto]"><label className="text-[10px] text-[#9299A8]">Template<select className={`${selectClass} mt-1`} value={selectedId} onChange={(event) => chooseTemplate(event.target.value)}>{templates.map((template) => <option key={template.id} value={template.id}>{template.name}{template.is_default ? " · Default" : ""}</option>)}</select></label><label className="text-[10px] text-[#9299A8]">Template name<input className={`${inputClass} mt-1`} value={name} maxLength={120} onChange={(event) => setName(event.target.value)} /></label><div className="flex items-end gap-2"><button disabled={busy || !selected} onClick={() => void save()} className="inline-flex h-9 items-center gap-1.5 rounded-md bg-[#477BFF] px-3 text-xs font-semibold text-white disabled:opacity-50"><Save size={14} />Save Template</button><button title="Reset template fields" disabled={busy} onClick={() => void reset()} className="grid size-9 place-items-center rounded-md border border-[#303744] text-[#C6CBD5] hover:border-[#477BFF] disabled:opacity-50"><RotateCcw size={14} /></button><button title="Delete template" disabled={busy || templates.length < 2} onClick={() => void removeTemplate()} className="grid size-9 place-items-center rounded-md border border-[#303744] text-[#9299A8] hover:border-red-400/50 hover:text-red-300 disabled:opacity-40"><Trash2 size={14} /></button></div></div>

    <div className="mt-4 grid gap-4 xl:grid-cols-2">
      <div className={`${cardClass} xl:col-span-2`}>
        <h4 className="mb-3 text-[11px] font-semibold uppercase tracking-wider text-[#8DABFF]">Airoboticworld format</h4>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <label className="text-[10px] text-[#9299A8]">Page name<input className={`${inputClass} mt-1`} value={draft.branding_settings.page_name} onChange={(event) => updateGroup("branding_settings", { page_name: event.target.value })} /></label>
          <label className="text-[10px] text-[#9299A8]">Username<input className={`${inputClass} mt-1`} value={draft.branding_settings.username} onChange={(event) => updateGroup("branding_settings", { username: event.target.value })} /></label>
          <label className="text-[10px] text-[#9299A8]">Header boundary<select className={`${selectClass} mt-1`} value={draft.original_header_settings.unit} onChange={(event) => updateGroup("original_header_settings", { unit: event.target.value as "pixels" | "percentage" })}><option value="percentage">Percent of source</option><option value="pixels">Pixels</option></select></label>
          <label className="text-[10px] text-[#9299A8]">Header height ({draft.original_header_settings.unit === "pixels" ? "px" : "%"})<input className={`${inputClass} mt-1`} type="number" min={draft.original_header_settings.unit === "pixels" ? 1 : 5} max={draft.original_header_settings.unit === "pixels" ? 10000 : 75} step={0.125} value={draft.original_header_settings.unit === "pixels" ? draft.original_header_settings.height_pixels : draft.original_header_settings.height_percent} onChange={(event) => updateGroup("original_header_settings", draft.original_header_settings.unit === "pixels" ? { height_pixels: Number(event.target.value) } : { height_percent: Number(event.target.value) })} /></label>
          <label className="text-[10px] text-[#9299A8]">Headline highlight<input className={`${inputClass} mt-1`} type="color" value={draft.headline_settings.highlight_color} onChange={(event) => updateGroup("headline_settings", { highlight_color: event.target.value })} /></label>
          <label className="text-[10px] text-[#9299A8]">Headline left margin (%)<input className={`${inputClass} mt-1`} type="number" min={0} max={25} step={0.1} value={draft.headline_settings.margin_left_percent} onChange={(event) => updateGroup("headline_settings", { margin_left_percent: Number(event.target.value) })} /></label>
          <label className="text-[10px] text-[#9299A8]">Upload brand logo (PNG)<input type="file" accept="image/png,.png" disabled={busy || !selected} onChange={(event) => { void uploadLogo(event.target.files?.[0]); event.target.value = ""; }} className="mt-1 block w-full text-[10px] text-[#9299A8] file:mr-2 file:rounded file:border-0 file:bg-[#252B36] file:px-2 file:py-2 file:text-[10px] file:text-white" /></label>
          <label className="text-[10px] text-[#9299A8]">Upload verified badge (PNG)<input type="file" accept="image/png,.png" disabled={busy || !selected} onChange={(event) => { void uploadBadge(event.target.files?.[0]); event.target.value = ""; }} className="mt-1 block w-full text-[10px] text-[#9299A8] file:mr-2 file:rounded file:border-0 file:bg-[#252B36] file:px-2 file:py-2 file:text-[10px] file:text-white" /></label>
        </div>
      </div>
      <div className={cardClass}>
        <h4 className="mb-3 text-[11px] font-semibold uppercase tracking-wider text-[#8DABFF]">Headline styling</h4>
        <div className="grid gap-3 sm:grid-cols-2">
          <label className="text-[10px] text-[#9299A8]">Font family<select className={`${selectClass} mt-1`} value={draft.headline_settings.font_family} onChange={(event) => updateGroup("headline_settings", { font_family: event.target.value, font_asset: null })}>{fonts.map((font) => <option key={font.file} value={font.family}>{font.family}</option>)}</select></label>
          <label className="text-[10px] text-[#9299A8]">Upload custom font<input type="file" accept=".ttf,.otf,.ttc" disabled={busy || !selected} onChange={(event) => { void uploadFont(event.target.files?.[0], "headline"); event.target.value = ""; }} className="mt-1 block w-full text-[10px] text-[#9299A8] file:mr-2 file:rounded file:border-0 file:bg-[#252B36] file:px-2 file:py-2 file:text-[10px] file:text-white" /></label>
          <label className="text-[10px] text-[#9299A8]">Size (% of video width)<input className={`${inputClass} mt-1`} type="number" min={2} max={12} step={0.1} value={draft.headline_settings.font_size} onChange={(event) => updateGroup("headline_settings", { font_size: Number(event.target.value) })} /></label>
          <label className="text-[10px] text-[#9299A8]">Weight<select className={`${selectClass} mt-1`} value={draft.headline_settings.font_weight} onChange={(event) => updateGroup("headline_settings", { font_weight: event.target.value as "normal" | "bold" })}><option value="normal">Regular</option><option value="bold">Bold</option></select></label>
          <label className="text-[10px] text-[#9299A8]">Text color<input className={`${inputClass} mt-1`} type="color" value={draft.headline_settings.color} onChange={(event) => updateGroup("headline_settings", { color: event.target.value })} /></label>
          <label className="text-[10px] text-[#9299A8]">Alignment<select className={`${selectClass} mt-1`} value={draft.headline_settings.alignment} onChange={(event) => updateGroup("headline_settings", { alignment: event.target.value as TemplateSettings["headline_settings"]["alignment"] })}><option value="left">Left</option><option value="center">Center</option><option value="right">Right</option></select></label>
          <label className="text-[10px] text-[#9299A8]">Position<select className={`${selectClass} mt-1`} value={draft.headline_settings.position} onChange={(event) => updateGroup("headline_settings", { position: event.target.value as TemplateSettings["headline_settings"]["position"] })}>{positions.map((position) => <option key={position} value={position}>{position.replaceAll("_", " ")}</option>)}</select></label>
          <label className="text-[10px] text-[#9299A8]">Line spacing<input className={`${inputClass} mt-1`} type="number" min={0.8} max={2.5} step={0.05} value={draft.headline_settings.line_spacing} onChange={(event) => updateGroup("headline_settings", { line_spacing: Number(event.target.value) })} /></label>
          <label className="text-[10px] text-[#9299A8]">Letter spacing (px)<input className={`${inputClass} mt-1`} type="number" min={0} max={12} value={draft.headline_settings.letter_spacing} onChange={(event) => updateGroup("headline_settings", { letter_spacing: Number(event.target.value) })} /></label>
          {draft.headline_settings.position === "custom" && <><label className="text-[10px] text-[#9299A8]">Custom X (%)<input className={`${inputClass} mt-1`} type="number" min={0} max={100} value={draft.headline_settings.x * 100} onChange={(event) => updateGroup("headline_settings", { x: Number(event.target.value) / 100 })} /></label><label className="text-[10px] text-[#9299A8]">Custom Y (%)<input className={`${inputClass} mt-1`} type="number" min={0} max={100} value={draft.headline_settings.y * 100} onChange={(event) => updateGroup("headline_settings", { y: Number(event.target.value) / 100 })} /></label></>}
        </div>
        <div className="mt-4 grid gap-2 text-[10px] text-[#C6CBD5] sm:grid-cols-2">
          <label className="flex items-center gap-2"><input type="checkbox" checked={draft.headline_settings.outline_enabled} onChange={(event) => updateGroup("headline_settings", { outline_enabled: event.target.checked })} />Outline text</label>
          <label className="flex items-center gap-2"><input type="checkbox" checked={draft.headline_settings.shadow_enabled} onChange={(event) => updateGroup("headline_settings", { shadow_enabled: event.target.checked })} />Text shadow</label>
          <label className="flex items-center gap-2"><input type="checkbox" checked={draft.headline_settings.background_enabled} onChange={(event) => updateGroup("headline_settings", { background_enabled: event.target.checked })} />Background box</label>
          <label className="flex items-center gap-2">Box opacity<input className="w-24 accent-[#477BFF]" type="range" min={0} max={1} step={0.05} value={draft.headline_settings.background_opacity} onChange={(event) => updateGroup("headline_settings", { background_opacity: Number(event.target.value) })} /></label>
        </div>
        <div className="mt-3 grid gap-3 sm:grid-cols-3"><label className="text-[10px] text-[#9299A8]">Outline color<input className={`${inputClass} mt-1`} type="color" value={draft.headline_settings.outline_color} onChange={(event) => updateGroup("headline_settings", { outline_color: event.target.value })} /></label><label className="text-[10px] text-[#9299A8]">Outline width<input className={`${inputClass} mt-1`} type="number" min={0} max={12} value={draft.headline_settings.outline_width} onChange={(event) => updateGroup("headline_settings", { outline_width: Number(event.target.value) })} /></label><label className="text-[10px] text-[#9299A8]">Shadow color<input className={`${inputClass} mt-1`} type="color" value={draft.headline_settings.shadow_color} onChange={(event) => updateGroup("headline_settings", { shadow_color: event.target.value })} /></label><label className="text-[10px] text-[#9299A8]">Shadow offset<input className={`${inputClass} mt-1`} type="number" min={0} max={20} value={draft.headline_settings.shadow_offset} onChange={(event) => updateGroup("headline_settings", { shadow_offset: Number(event.target.value) })} /></label><label className="text-[10px] text-[#9299A8]">Background<input className={`${inputClass} mt-1`} type="color" value={draft.headline_settings.background_color} onChange={(event) => updateGroup("headline_settings", { background_color: event.target.value })} /></label><label className="text-[10px] text-[#9299A8]">Background padding<input className={`${inputClass} mt-1`} type="number" min={0} max={100} value={draft.headline_settings.background_padding} onChange={(event) => updateGroup("headline_settings", { background_padding: Number(event.target.value) })} /></label></div>
      </div>

      <div className="space-y-4">
        <div className={cardClass}>
          <h4 className="mb-3 text-[11px] font-semibold uppercase tracking-wider text-[#8DABFF]">Logo overlay</h4>
          <div className="grid gap-3 sm:grid-cols-2"><label className="text-[10px] text-[#9299A8]">Upload transparent PNG<input type="file" accept="image/png,.png" disabled={busy || !selected} onChange={(event) => { void uploadLogo(event.target.files?.[0]); event.target.value = ""; }} className="mt-1 block w-full text-[10px] text-[#9299A8] file:mr-2 file:rounded file:border-0 file:bg-[#252B36] file:px-2 file:py-2 file:text-[10px] file:text-white" /></label><p className="self-end text-[10px] text-[#747D8D]">{draft.logo_settings.asset_filename ? "Logo uploaded" : "No logo uploaded"}</p>
            <label className="text-[10px] text-[#9299A8]">Size (% width)<input className={`${inputClass} mt-1`} type="number" min={3} max={35} value={draft.logo_settings.size_percent} onChange={(event) => updateGroup("logo_settings", { size_percent: Number(event.target.value) })} /></label><label className="text-[10px] text-[#9299A8]">Opacity<input className={`${inputClass} mt-1`} type="number" min={0} max={1} step={0.05} value={draft.logo_settings.opacity} onChange={(event) => updateGroup("logo_settings", { opacity: Number(event.target.value) })} /></label><label className="text-[10px] text-[#9299A8]">Position<select className={`${selectClass} mt-1`} value={draft.logo_settings.position} onChange={(event) => updateGroup("logo_settings", { position: event.target.value as TemplateSettings["logo_settings"]["position"] })}>{["top_left", "top_right", "bottom_left", "bottom_right", "custom"].map((position) => <option key={position} value={position}>{position.replaceAll("_", " ")}</option>)}</select></label>
          </div>
          {draft.logo_settings.position === "custom" && <div className="mt-3 grid grid-cols-2 gap-3"><label className="text-[10px] text-[#9299A8]">X (%)<input className={`${inputClass} mt-1`} type="number" min={0} max={100} value={draft.logo_settings.x * 100} onChange={(event) => updateGroup("logo_settings", { x: Number(event.target.value) / 100 })} /></label><label className="text-[10px] text-[#9299A8]">Y (%)<input className={`${inputClass} mt-1`} type="number" min={0} max={100} value={draft.logo_settings.y * 100} onChange={(event) => updateGroup("logo_settings", { y: Number(event.target.value) / 100 })} /></label></div>}
        </div>
        <div className={cardClass}>
          <h4 className="mb-3 text-[11px] font-semibold uppercase tracking-wider text-[#8DABFF]">Username overlay</h4>
          <div className="grid gap-3 sm:grid-cols-2"><label className="text-[10px] text-[#9299A8]">Social username<input className={`${inputClass} mt-1`} placeholder="@yourname" maxLength={80} value={draft.username_settings.text} onChange={(event) => updateGroup("username_settings", { text: event.target.value })} /></label><label className="text-[10px] text-[#9299A8]">Font<select className={`${selectClass} mt-1`} value={draft.username_settings.font_family} onChange={(event) => updateGroup("username_settings", { font_family: event.target.value, font_asset: null })}>{fonts.map((font) => <option key={font.file} value={font.family}>{font.family}</option>)}</select></label><label className="text-[10px] text-[#9299A8]">Upload username font<input type="file" accept=".ttf,.otf,.ttc" disabled={busy || !selected} onChange={(event) => { void uploadFont(event.target.files?.[0], "username"); event.target.value = ""; }} className="mt-1 block w-full text-[10px] text-[#9299A8] file:mr-2 file:rounded file:border-0 file:bg-[#252B36] file:px-2 file:py-2 file:text-[10px] file:text-white" /></label><label className="text-[10px] text-[#9299A8]">Size (% width)<input className={`${inputClass} mt-1`} type="number" min={1} max={8} step={0.1} value={draft.username_settings.font_size} onChange={(event) => updateGroup("username_settings", { font_size: Number(event.target.value) })} /></label><label className="text-[10px] text-[#9299A8]">Text color<input className={`${inputClass} mt-1`} type="color" value={draft.username_settings.color} onChange={(event) => updateGroup("username_settings", { color: event.target.value })} /></label><label className="text-[10px] text-[#9299A8]">Position<select className={`${selectClass} mt-1`} value={draft.username_settings.position} onChange={(event) => updateGroup("username_settings", { position: event.target.value as TemplateSettings["username_settings"]["position"] })}>{positions.map((position) => <option key={position} value={position}>{position.replaceAll("_", " ")}</option>)}</select></label></div>
          <div className="mt-3 flex flex-wrap gap-4 text-[10px] text-[#C6CBD5]"><label className="flex items-center gap-2"><input type="checkbox" checked={draft.username_settings.background_enabled} onChange={(event) => updateGroup("username_settings", { background_enabled: event.target.checked })} />Background</label><label className="flex items-center gap-2"><input type="checkbox" checked={draft.username_settings.include_logo_icon} onChange={(event) => updateGroup("username_settings", { include_logo_icon: event.target.checked })} />Small logo icon</label></div>
        </div>
        <div className={cardClass}><h4 className="mb-3 text-[11px] font-semibold uppercase tracking-wider text-[#8DABFF]">Video output</h4><div className="grid gap-3 sm:grid-cols-2"><label className="text-[10px] text-[#9299A8]">Video codec<select disabled className={`${selectClass} mt-1 opacity-80`} value={draft.video_settings.codec}><option value="libx264">H.264</option></select></label><label className="text-[10px] text-[#9299A8]">Format<select disabled className={`${selectClass} mt-1 opacity-80`} value={draft.video_settings.output_format}><option value="mp4">MP4</option></select></label><label className="text-[10px] text-[#9299A8]">Quality<select className={`${selectClass} mt-1`} value={draft.video_settings.quality} onChange={(event) => updateGroup("video_settings", { quality: event.target.value as TemplateSettings["video_settings"]["quality"] })}><option value="high">High</option><option value="balanced">Balanced</option><option value="small">Smaller file</option></select></label><label className="flex items-center gap-2 self-end pb-2 text-[10px] text-[#C6CBD5]"><input type="checkbox" checked={draft.video_settings.preserve_aspect_ratio} onChange={(event) => updateGroup("video_settings", { preserve_aspect_ratio: event.target.checked })} />Preserve source aspect ratio</label></div></div>
      </div>
    </div>

    <div className="mt-4 rounded-lg border border-[#252B36] bg-[#10131A] p-4"><div className="flex flex-col gap-3 sm:flex-row sm:items-end"><div className="flex-1"><h4 className="text-xs font-semibold">Preview Template</h4><p className="mt-1 text-[10px] text-[#9299A8]">A frame is extracted from the selected source video and styled with the current unsaved settings.</p></div><label className="w-full text-[10px] text-[#9299A8] sm:max-w-xs">Source video<select className={`${selectClass} mt-1`} value={previewReel} onChange={(event) => setPreviewReel(event.target.value)}><option value="">Choose a downloaded video</option>{renderable.map((reel) => <option key={reel.id} value={reel.id}>{reel.title}</option>)}</select></label><button disabled={busy || !previewReel || !selected} onClick={() => void preview()} className="inline-flex h-9 items-center justify-center gap-1.5 rounded-md border border-[#303744] px-3 text-xs text-[#D8DCE5] hover:border-[#477BFF] disabled:opacity-50">{busy ? <LoaderCircle size={14} className="animate-spin" /> : <Eye size={14} />}Preview Template</button></div>{previewUrl && <div className="mt-4 flex justify-center"><img src={previewUrl} alt="Preview of the selected branding template on the chosen video frame" className="max-h-[520px] max-w-full rounded-lg border border-[#303744] bg-black object-contain" /></div>}</div>
    {notice && <p role="status" className="mt-3 flex items-center gap-2 text-xs text-green-300"><Check size={14} />{notice}</p>}{error && <p role="alert" className="mt-3 text-xs text-red-300">{error}</p>}
  </section>;
}
