// Host reference for Stories15M (docs/DDR_ARCH_PLAN.md P4): the llama2.c forward() of run.c (the same code as reference.c uses for Stories260K),
// compiled with -ffp-contract=off (no FMA), greedy decoding from the start token 1.
// usage: ref15 <model.bin> [steps] [out_prefix]
//   prints the config and the greedy token ids; with out_prefix writes <prefix>_logits_<pos+1>.bin (vocab floats) for pos 0, 15, 31 ... and
//   <prefix>_kv_<pos+1>.bin (the KV cache before the step at pos) for the same positions, in the llama2.c layout [layer][seq][kv_dim].
#define main original_main
#include "../run.c"
#undef main
int main(int argc, char** argv) {
    if (argc < 2) { fprintf(stderr, "usage: %s model.bin [steps] [out_prefix]\n", argv[0]); return 2; }
    int steps = argc > 2 ? atoi(argv[2]) : 24; const char* pre = argc > 3 ? argv[3] : NULL;
    Transformer t; build_transformer(&t, argv[1]);
    Config* c = &t.config;
    printf("config dim=%d hidden=%d layers=%d heads=%d kv_heads=%d vocab=%d seq=%d\n", c->dim, c->hidden_dim, c->n_layers, c->n_heads, c->n_kv_heads, c->vocab_size, c->seq_len);
    int token = 1; int kv_dim = (c->dim * c->n_kv_heads) / c->n_heads;
    printf("tokens:");
    for (int pos = 0; pos < steps && pos < c->seq_len; pos++) {
        int save = pre && (pos == 0 || pos % 16 == 15);
        if (save) {
            char name[200]; snprintf(name, sizeof name, "%s_kv_%d.bin", pre, pos + 1); FILE* f = fopen(name, "wb");
            fwrite(t.state.key_cache, 4, (size_t)c->n_layers * c->seq_len * kv_dim, f); fwrite(t.state.value_cache, 4, (size_t)c->n_layers * c->seq_len * kv_dim, f); fclose(f);
        }
        float* r = forward(&t, token, pos);
        if (save) { char name[200]; snprintf(name, sizeof name, "%s_logits_%d.bin", pre, pos + 1); FILE* f = fopen(name, "wb"); fwrite(r, 4, c->vocab_size, f); fclose(f); }
        int best = 0; for (int i = 1; i < c->vocab_size; i++) if (r[i] > r[best]) best = i;
        printf(" %d", best); fflush(stdout);
        token = best;
    }
    printf("\n");
    return 0;
}
