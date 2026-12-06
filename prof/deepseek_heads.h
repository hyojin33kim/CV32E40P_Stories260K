#ifndef DEEPSEEK_HEADS_H
#define DEEPSEEK_HEADS_H
// Synthetic shared-KV attention. FP32, no RoPE/SWA/sink/FP4; N=512.
#define HN 512u
#define HT 16u
#define HGMAX 16u
#define HDMAX 65u
#define HSSTRIDE 68u
#define K512 0x1.0527dcp-4f
#define HKV 0x010000u
#define HQDDR 0x100000u
#define HOUT 0x140000u
#define HSPILL 0x170000u
#define HSUMOUT 0x180000u
#define HPACK 0x200000u
#define HQ 0x208100u
#define HACC 0x210200u
#define HSCORE 0x218300u
#define HSUM 0x219500u
#define HIDX 0x219600u
#define HCFG 0x219800u
#define HRES 0x219900u
#endif
