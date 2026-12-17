import { ApiError } from "@satset/api-client";

export interface ErrorInfo {
  title: string;
  message: string;
  hint: string;
  code: string;
}

/** Translate an unknown query error into a clear Indonesian explanation. */
export function describeApiError(error: unknown): ErrorInfo {
  if (error instanceof ApiError) {
    if (error.code === "network_error" || error.code === "timeout") {
      return {
        title: "Backend tidak dapat dihubungi",
        message: error.message,
        hint: "Jalankan backend dari terminal proyek dengan perintah: npm run dev:api",
        code: error.code,
      };
    }
    if (error.code === "invalid_response") {
      return {
        title: "Respons backend tidak dikenali",
        message: error.message,
        hint: "Periksa alamat API di Settings. Pastikan alamat menunjuk ke backend ULTIMATE AUTO VIDEO STUDIO.",
        code: error.code,
      };
    }
    return {
      title: "Backend membalas dengan error",
      message: error.message,
      hint: "Periksa log backend dan pastikan database dapat diakses.",
      code: `http_${error.status}`,
    };
  }

  return {
    title: "Pemeriksaan gagal",
    message: error instanceof Error ? error.message : "Terjadi kesalahan yang tidak diketahui.",
    hint: "Coba uji ulang koneksi. Jika masalah berlanjut, periksa log backend.",
    code: "unknown",
  };
}
