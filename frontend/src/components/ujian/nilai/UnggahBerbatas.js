import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Loader2, X } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { BATAS_UNGGAH_MS } from '@/lib/ujianNilai';

/**
 * Unggahan berkas yang dapat dibatalkan & berbatas waktu: `jalankan(fn)` memanggil fn(signal) dengan AbortController
 * baru; `batal()` menghentikan unggahan yang sedang berjalan; `detik` = lama unggahan berjalan. Unggahan dibatalkan
 * otomatis saat komponen dilepas.
 */
export function useUnggahBerbatas() {
  const [proses, setProses] = useState(false);
  const [detik, setDetik] = useState(0);
  const pengendali = useRef(null);

  useEffect(() => {
    if (!proses) return undefined;
    setDetik(0);
    const t = setInterval(() => setDetik((d) => d + 1), 1000);
    return () => clearInterval(t);
  }, [proses]);
  useEffect(() => () => pengendali.current?.abort(), []);

  const jalankan = useCallback(async (fn) => {
    const c = new AbortController();
    pengendali.current = c;
    setProses(true);
    try {
      return await fn(c.signal);
    } finally {
      if (pengendali.current === c) pengendali.current = null;
      setProses(false);
    }
  }, []);
  const batal = useCallback(() => pengendali.current?.abort(), []);
  return { proses, detik, jalankan, batal };
}

/** Baris status selama unggahan: lama berjalan, batas waktu, dan tombol Batalkan. */
export function StatusUnggah({ detik, onBatal, testid = 'status-unggah' }) {
  const batas = BATAS_UNGGAH_MS / 1000;
  return (
    <div className="mt-2 flex flex-wrap items-center justify-between gap-2 rounded-lg border border-sky-200 bg-sky-50 px-3 py-2 text-xs text-sky-900" role="status" data-testid={testid}>
      <span className="flex items-center gap-2">
        <Loader2 className="h-3.5 w-3.5 animate-spin motion-reduce:animate-none" />
        Mengunggah berkas… {detik} detik (dibatalkan otomatis setelah {batas} detik)
      </span>
      <Button type="button" size="sm" variant="outline" onClick={onBatal} className="h-7 gap-1 border-sky-300 bg-white px-2 text-xs" data-testid={`${testid}-batal`}>
        <X className="h-3.5 w-3.5" /> Batalkan
      </Button>
    </div>
  );
}
