import { toast } from "sonner";

const FOREST = "#1D3525";
const CREAM = "#EFE8D3";
const CANVAS = "#FBF8EE";
const BRASS = "#A9823F";
const SAGE = "#5C6B5E";

function fit(ctx: CanvasRenderingContext2D, text: string, font: (px: number) => string, start: number, maxW: number) {
  let size = start;
  ctx.font = font(size);
  while (ctx.measureText(text).width > maxW && size > 24) {
    size -= 4;
    ctx.font = font(size);
  }
}

/** Square 1080×1080 Skill Master card drawn in the browser (works offline, matches the PDF certificate). */
function loadLogo(): Promise<HTMLImageElement | null> {
  return new Promise((resolve) => {
    const img = new Image();
    img.onload = () => resolve(img);
    img.onerror = () => resolve(null);
    img.src = "/api/brand/logo-512.png";
  });
}

async function drawCard(o: { dogName: string; skillName: string; ownerName: string; date?: string }): Promise<Blob> {
  await document.fonts?.ready;
  const s = 1080;
  const c = document.createElement("canvas");
  c.width = s;
  c.height = s;
  const ctx = c.getContext("2d")!;
  const serif = getComputedStyle(document.documentElement).getPropertyValue("--font-heading").trim() || "Georgia, serif";
  ctx.fillStyle = CANVAS;
  ctx.fillRect(0, 0, s, s);
  ctx.strokeStyle = FOREST;
  ctx.lineWidth = 14;
  ctx.beginPath();
  ctx.roundRect(36, 36, s - 72, s - 72, 36);
  ctx.stroke();
  ctx.strokeStyle = "#D8CBA8";
  ctx.lineWidth = 2;
  ctx.beginPath();
  ctx.roundRect(62, 62, s - 124, s - 124, 24);
  ctx.stroke();
  // club logo (falls back to a drawn mountain seal)
  const logo = await loadLogo();
  if (logo) {
    ctx.save();
    ctx.beginPath();
    ctx.roundRect(s / 2 - 80, 130, 160, 160, 28);
    ctx.clip();
    ctx.drawImage(logo, s / 2 - 80, 130, 160, 160);
    ctx.restore();
  } else {
    ctx.fillStyle = FOREST;
    ctx.beginPath();
    ctx.arc(s / 2, 210, 70, 0, Math.PI * 2);
    ctx.fill();
    ctx.strokeStyle = CREAM;
    ctx.lineWidth = 6;
    ctx.lineJoin = "round";
    ctx.beginPath();
    ctx.moveTo(s / 2 - 42, 232);
    ctx.lineTo(s / 2 - 12, 186);
    ctx.lineTo(s / 2 + 4, 208);
    ctx.lineTo(s / 2 + 18, 194);
    ctx.lineTo(s / 2 + 44, 232);
    ctx.closePath();
    ctx.stroke();
  }
  ctx.textAlign = "center";
  ctx.fillStyle = BRASS;
  ctx.font = "700 26px system-ui, sans-serif";
  ctx.fillText("W I L D   H O U N D   C L U B", s / 2, 330);
  ctx.fillStyle = FOREST;
  ctx.font = `700 60px ${serif}`;
  ctx.fillText("Skill Master", s / 2, 420);
  ctx.fillStyle = SAGE;
  ctx.font = `italic 34px ${serif}`;
  ctx.fillText("Congratulations to", s / 2, 490);
  ctx.fillStyle = FOREST;
  fit(ctx, o.dogName, (px) => `700 ${px}px ${serif}`, 120, s - 220);
  ctx.fillText(o.dogName, s / 2, 610);
  ctx.strokeStyle = "#D8CBA8";
  ctx.beginPath();
  ctx.moveTo(s / 2 - 260, 645);
  ctx.lineTo(s / 2 + 260, 645);
  ctx.stroke();
  ctx.fillStyle = SAGE;
  ctx.font = "32px system-ui, sans-serif";
  ctx.fillText("mastered all four levels of", s / 2, 705);
  ctx.fillStyle = FOREST;
  fit(ctx, `“${o.skillName}”`, (px) => `700 ${px}px ${serif}`, 58, s - 220);
  ctx.fillText(`“${o.skillName}”`, s / 2, 780);
  ctx.fillStyle = FOREST;
  ctx.beginPath();
  ctx.roundRect(s / 2 - 190, 830, 380, 64, 32);
  ctx.fill();
  ctx.fillStyle = CREAM;
  ctx.font = "700 28px system-ui, sans-serif";
  ctx.fillText("SKILL MASTER", s / 2, 873);
  ctx.fillStyle = SAGE;
  ctx.font = "24px system-ui, sans-serif";
  ctx.fillText(`Trained by ${o.ownerName}${o.date ? ` · ${o.date}` : ""}`, s / 2, 960);
  return new Promise((res, rej) => c.toBlob((b) => (b ? res(b) : rej(new Error("render"))), "image/png"));
}

/** One tap: opens the phone's share sheet (Instagram, Facebook, WhatsApp…) or downloads the image on desktop. */
export async function shareSkillCard(o: { dogName: string; skillName: string; ownerName: string; date?: string }): Promise<void> {
  try {
    const blob = await drawCard(o);
    const name = `${o.dogName}-${o.skillName}`.replace(/[^\w-]+/g, "-").toLowerCase() + "-skill-master.png";
    const file = new File([blob], name, { type: "image/png" });
    const text = `${o.dogName} is a Wild Hound Club Skill Master in ${o.skillName}!`;
    if (navigator.canShare?.({ files: [file] })) {
      await navigator.share({ files: [file], title: "Skill Master", text });
      return;
    }
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = name;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 2000);
    toast.success("Image saved — post it anywhere you like");
  } catch (e) {
    if (e instanceof DOMException && e.name === "AbortError") return; // closed the share sheet
    toast.error("Couldn't create the image. Please try again.");
  }
}
