// Always re-encodes to a JPEG the server and every browser can handle (phones send HEIC, huge or extension-less files).
export async function compress(file: File): Promise<Blob> {
  try {
    const bmp = await createImageBitmap(file, { imageOrientation: "from-image" });
    const scale = Math.min(1, 1400 / Math.max(bmp.width, bmp.height));
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(bmp.width * scale);
    canvas.height = Math.round(bmp.height * scale);
    canvas.getContext("2d")!.drawImage(bmp, 0, 0, canvas.width, canvas.height);
    bmp.close();
    const out = await new Promise<Blob | null>((res) => canvas.toBlob(res, "image/jpeg", 0.85));
    return out && out.size > 0 ? out : file;
  } catch {
    return file; // the browser can't decode it (e.g. HEIC outside Safari) — send as-is, the server checks the bytes
  }
}
