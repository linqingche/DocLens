<script setup lang="ts">
import { ref } from "vue";
const file = ref<File>(),
  question = ref(""),
  busy = ref(false),
  error = ref("");
const hits = ref<{ location: string; text: string }[]>();
function pick(e: Event) {
  file.value = (e.target as HTMLInputElement).files?.[0];
  hits.value = undefined;
  error.value = "";
}
async function submit() {
  if (!file.value || busy.value) return;
  busy.value = true;
  error.value = "";
  hits.value = undefined;
  try {
    if (file.value.size > 8388608) throw Error("文件不能超过 8 MiB");
    const r = await fetch("/file-search", {
      method: "POST",
      headers: { "X-Question": encodeURIComponent(question.value.trim()) },
      body: file.value,
    });
    const data = await r.json();
    if (!r.ok) throw Error(data.detail);
    hits.value = data.hits;
  } catch (e) {
    error.value = String(e);
  } finally {
    busy.value = false;
  }
}
</script>
<template>
  <form class="panel composer" @submit.prevent="submit">
    <input
      type="file"
      accept=".pdf,.docx"
      aria-label="选择本地文件"
      :disabled="busy"
      @change="pick"
    />
    <textarea
      placeholder="输入问题或关键词，例如，验收标准是什么？"
      maxlength="300"
      v-model="question"
      :disabled="busy"
      @input="hits = undefined"
    ></textarea>
    <div class="line">
      <small>PDF / DOCX · 8 MiB 以内</small
      ><button class="primary" :disabled="busy || !file || !question.trim()">
        {{ busy ? "查找中…" : "查找原文" }}
      </button>
    </div>
  </form>
  <p v-if="error" class="warn">{{ error }}</p>
  <p v-if="hits && !hits.length" class="warn">未找到相关原文，请换个关键词。</p>
  <section v-for="(hit, i) in hits" :key="i" class="panel answer">
    <b class="tag">{{ hit.location }}</b>
    <p>{{ hit.text }}</p>
  </section>
</template>
<style scoped>
input {
  max-width: 100%;
  margin: 12px 0;
}
p {
  line-height: 1.8;
  overflow-wrap: anywhere;
}
section {
  margin-top: 16px;
}
</style>
