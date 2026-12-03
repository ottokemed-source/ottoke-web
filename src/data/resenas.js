import { readAll, z } from './content.js';

// Reviews of Ottoke: tools/importar_resenas.py writes them from the reviews form, switched off;
// the clients switch on the ones to show in the console ("Reseñas"). The three examples
// (sample: true) count only on the draft preview, never on the live site.
const preview = (process.env.CF_PAGES_BRANCH ?? 'main') !== 'main';

export const resenas = readAll(
  'resenas',
  z.object({
    nombre: z.string().trim().min(1).max(60),
    estrellas: z.number().int().min(1).max(5),
    texto: z.string().trim().min(1).max(1000),
    compro: z.string().trim().max(120).optional(),
    fecha: z.string().regex(/^\d{4}-\d{2}-\d{2}$/),
    visible: z.boolean().default(false),
    sample: z.boolean().default(false),
  }),
)
  .filter((r) => r.visible && (!r.sample || preview))
  .sort((a, b) => b.fecha.localeCompare(a.fecha));

export const promedio = resenas.length ? resenas.reduce((sum, r) => sum + r.estrellas, 0) / resenas.length : null;

// a wall of one or two reviews looks empty: the cards wait for three (Maks, 2026-12-03)
export const conTarjetas = resenas.length >= 3;
