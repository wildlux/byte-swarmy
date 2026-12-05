# 🖥️ Hardware Tiers — Matrice decisionale (H7)

_Fonte: `CORE/hardware_detector.py` (`classify_tier` H1, soglie; `hardware_decision` H7)._

## Matrice decisionale live/teacher per configurazione

| Configurazione | RAM | VRAM | GPU | Tier | Live class | Teacher offline |
|---|---:|---:|---|---:|---|---|
| GTX 1050 4GB + 32GB RAM | 32 | 4 | nvidia_cuda | medium | 3b | ✅ via RAM (≥24 GB) |
| Small (conservativo) | 8 | 4 | nvidia_cuda | small | 3b | ❌ (RAM<24, VRAM<16) |
| Wide | 64 | 24 | nvidia_cuda | large | 14b+ | ✅ |

Regole di calcolo (H1/H7):

1. **Tier** = massimo tra tier RAM e tier VRAM (small <16/8, medium 16–47.9/8–19.9, large ≥48/≥20).
2. **Live class** dal VRAM: 3b <10 GB, 7b 10–19.9, 14b+ ≥20 — la RAM da sola non alza la live.
3. **Teacher offline** sbloccato se RAM ≥24 GB **oppure** VRAM ≥16 GB.
4. **Nota esplicita**: la GTX 1050 4GB resta il **limite** per il live 3b (VRAM <10 GB); con 32 GB di RAM il teacher si sblocca, ma la classe live resta 3b.

## Cosa serve per il prossimo step live

- Gate termico valido (fan_rpm > 0, temp_c ≤ 60, cooldown) — 🔒 bloccato.
- Modelli teacher `granite4:7b-a1b-h` / 14b — 🔒 bloccato.
- Con questi, H4–H6 (distillazione teacher) e poi C5/B4–B5 per i run Middle.

> Implementazione correlata: `CORE/hardware_detector.py` (`HARDWARE_DECISION_MATRIX`,
> `hardware_decision`); test: `tests/test_hardware_decision.py`.
