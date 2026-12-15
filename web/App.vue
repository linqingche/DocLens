<script setup lang="ts">
import FileSearch from "./FileSearch.vue";
import { ref, computed, onMounted } from "vue";
import {
  BookOpenText,
  Layers3,
  ChartColumn,
  ArrowUpRight,
  ArrowRight,
  ChevronRight,
  Search,
  ScanSearch,
  Database,
  X,
  Clock3,
  ExternalLink,
  FileText,
  GitCompareArrows,
} from "lucide-vue-next";
const tabs = ["文档问答", "检索对比", "评测记录", "本地文件"],
  icons = [BookOpenText, Layers3, ChartColumn, FileText];
const examples = [
  "我要接收几百兆的视频，担心一次全放进内存。接口参数该怎么选？",
  "我想同时上传大视频和标题。文件参数怎么选？标题还能按普通 JSON 请求体传吗？",
  "我们团队线上网关今天实际配置的上传大小上限是多少 MB？",
];
const modes: Record<string, string> = {
  A: "关键词",
  B: "向量",
  C: "RRF 融合",
  D: "混合重排",
};
const labels: Record<string, string> = {
  answered: "已回答",
  refused: "证据不足",
  partial: "部分回答",
  error: "生成失败",
  timeout: "请求超时",
};
const tab = ref(0),
  query = ref(""),
  busy = ref(false),
  error = ref(""),
  mode = ref("D"),
  provider = ref("extract");
const info = ref<any>({}),
  result = ref<any>(),
  runs = ref<string[]>([]),
  run = ref(""),
  report = ref<any>(),
  detail = ref<any>(),
  selected = ref<any>(),
  blocks = ref<any[]>([]),
  focus = ref(""),
  failed = ref(false),
  filter = ref("D"),
  limit = ref(5);
const rows = computed(
  () =>
    report.value?.rows.filter((x: any) => !failed.value || problem(x)) || [],
);
const idx = computed(
  () => result.value?.index || report.value?.config.index || info.value.index,
);
function problem(x: any) {
  const o = x.outputs[filter.value];
  return (
    (filter.value === "D" &&
      report.value?.comparison?.judgments?.[x.qid]?.correct === false) ||
    (x.answerable &&
      (!x.metrics[filter.value].full ||
        (o && o.covered.length < x.evidence_groups.length))) ||
    (o && ["timeout", "error"].includes(o.status)) ||
    (o && (o.status === "refused") === x.answerable)
  );
}
const pct = (v: number) => (100 * v).toFixed(1) + "%";
async function api(path: string, body?: unknown) {
  const r = await fetch(
    path,
    body
      ? {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        }
      : {},
  );
  if (!r.ok) throw Error((await r.json()).detail || "请求失败");
  return r.json();
}
async function execute(index = tab.value) {
  if (!query.value.trim() || busy.value) return;
  busy.value = true;
  error.value = "";
  selected.value = null;
  focus.value = "";
  tab.value = index;
  try {
    result.value = await api(index === 0 ? "/ask" : "/search", {
      query: query.value,
      mode: index === 0 ? mode.value : "D",
      provider: provider.value,
    });
  } catch (e) {
    error.value = String(e);
  } finally {
    busy.value = false;
  }
}
async function choose(n: number) {
  if (busy.value) return;
  selected.value = null;
  detail.value = null;
  error.value = "";
  tab.value = n;
  if (
    n === 1 &&
    query.value.trim() &&
    (!result.value?.order.D || result.value.query !== query.value)
  )
    await execute(1);
  if (n === 2) {
    try {
      runs.value = await api("/runs");
      if (!run.value || !runs.value.includes(run.value))
        run.value = runs.value[0];
      if (run.value) await openReport();
    } catch (e) {
      error.value = String(e);
    }
  }
}
async function openReport() {
  detail.value = null;
  report.value = await api("/runs/" + run.value);
}
async function source(r: any) {
  selected.value = r;
  blocks.value = [];
  focus.value = r.chunk_id;
  const b = await api("/source/" + idx.value + "/" + r.chunk_id);
  if (selected.value === r) blocks.value = b;
}
async function compareCase() {
  const row = await api("/runs/" + run.value + "/" + detail.value.qid);
  query.value = row.query;
  result.value = { ...row, index: report.value.config.index };
  tab.value = 1;
  detail.value = null;
  focus.value = "";
  limit.value = 20;
}
onMounted(async () => {
  try {
    info.value = await api("/info");
  } catch (e) {
    error.value = String(e);
  }
});
</script>
<template>
  <header>
    <div class="wrap bar">
      <strong class="brand"><ScanSearch /> DocLens</strong>
      <nav>
        <button
          v-for="(t, i) in tabs"
          :class="{ active: tab === i }"
          @click="choose(i)"
        >
          <component :is="icons[i]" />{{ t }}
        </button>
      </nav>
      <span class="online" v-if="info.device"
        ><i />{{ info.device === "cuda" ? "GPU" : "CPU" }} 在线</span
      >
    </div>
  </header>
  <main class="wrap" :class="{ narrow: tab === 0 }">
    <div v-if="tab !== 3" class="eyebrow">
      <Database /> FASTAPI 中文教程 <span> / </span>{{ info.docs || "…" }} 页 ·
      {{ info.chunks || "…" }} 个片段
    </div>
    <h1>
      {{
        ["查一查 FastAPI 文档", "对比检索排名", "查看评测结果", "查找文件原文"][
          tab
        ]
      }}
    </h1>
    <p class="intro">
      {{
        [
          "用自己的话描述问题，点击回答中的编号核对原文。",
          "悬停卡片可追踪同一片段。点击卡片查看原文和各阶段名次。",
          "按快照和配置比较结果，点开题目检查证据和实际回答。",
          "在本机按关键词检索，返回最多三段原文。文件不会保存或发给大模型。",
        ][tab]
      }}
    </p>
    <div v-if="error && tab !== 3" class="warn">{{ error }}</div>
    <FileSearch v-if="tab === 3" />
    <template v-else-if="tab !== 2">
      <form class="panel composer" @submit.prevent="execute()">
        <textarea
          v-model="query"
          placeholder="例如，上传大视频时怎样避免一次读入内存？"
          maxlength="300"
          @keydown.enter.exact.prevent="execute()"
        ></textarea>
        <div class="line">
          <template v-if="!tab"
            ><select v-model="mode" aria-label="检索模式">
              <option v-for="(m, k) in modes" :value="k">{{ m }}</option>
            </select>
            <select v-model="provider" aria-label="生成方式">
              <option value="extract">本地 · 原文抽取</option>
              <option value="local">本地 · Qwen 1.5B</option>
              <option value="deepseek" :disabled="!info.deepseek">
                DeepSeek {{ info.deepseek ? "" : "· 未配置" }}
              </option>
            </select></template
          >
          <button class="primary" :disabled="busy || !query.trim()">
            {{ busy ? "正在处理…" : tab ? "开始检索" : "提问" }} <ArrowRight />
          </button>
        </div>
      </form>
      <div v-if="busy" class="loading"></div>
      <section v-if="!result || (!tab && !result.status)" class="samples">
        <h3>试试这些问题</h3>
        <button
          class="panel sample"
          v-for="(s, i) in examples"
          @click="
            query = s;
            execute();
          "
        >
          <b>0{{ i + 1 }}</b
          ><span>{{ s }}</span
          ><ArrowUpRight />
        </button>
      </section>
      <section v-else-if="!tab" class="panel answer">
        <div class="line">
          <b class="tag">{{ labels[result.status] }}</b><small
            >{{ modes[result.mode] }} ·
            {{
              result.method === "原文抽取"
                ? "原文抽取"
                : result.method === "规则"
                  ? "证据规则"
                  : result.method === "local"
                    ? "Qwen 1.5B"
                    : "DeepSeek"
            }}</small
          ><small class="right"><Clock3 />{{ result.total_ms }} ms</small>
        </div>
        <h3 v-if="query !== result.query">{{ result.query }}</h3>
        <p v-for="c in result.claims" class="quote">
          {{ c.text }}
          <button
            v-for="n in c.refs"
            class="cite"
            @click="source(result.citations.find((x: any) => x.number === n))"
          >
            [{{ n }}]
          </button>
        </p>
        <p v-for="m in result.missing" class="warn">{{ m }}</p>
        <div v-if="result.citations.length" class="sources">
          <h4>引用原文 · {{ result.citations.length }}</h4>
          <button v-for="r in result.citations" @click="source(r)">
            <b>[{{ r.number }}]</b>{{ r.heading_path }}<ChevronRight />
          </button>
        </div>
        <div class="line foot">
          <button
            @click="
              query = result.query;
              choose(1);
            "
          >
            <GitCompareArrows />比较排名</button
          ><a :href="'/traces/' + result.trace_id" target="_blank"
            >处理记录 <ExternalLink
          /></a>
        </div>
      </section>
      <section v-else-if="result.order.D">
        <small
          v-if="
            result.retrieval_query && result.query !== result.retrieval_query
          "
          >实际检索词　{{ result.retrieval_query }}</small
        >
        <div class="line toolbar">
          <strong>{{ result.qid || "检索结果" }}</strong><small
            >橙色表示融合前五在重排后落出前五，★ 为标注依据</small
          ><select class="right" v-model="limit">
            <option v-for="n in [5, 10, 20, 30]" :value="n">
              前 {{ n }} 条
            </option>
          </select>
        </div>
        <div class="columns">
          <article v-for="(m, k) in modes">
            <h3>
              {{ k }} · {{ m }} <small>{{ result.timing[k] }} ms</small>
            </h3>
            <button
              v-for="(id, j) in result.order[k].slice(0, limit)"
              class="panel card"
              :class="{
                lit: focus === id,
                lost:
                  result.items[id].ranks.C <= 5 &&
                  (result.items[id].ranks.D || 99) > 5,
              }"
              @mouseenter="focus = id"
              @click="source(result.items[id])"
            >
              <div class="line">
                <b
                  >#{{ Number(j) + 1 }}
                  {{ result.hits?.[id]?.length ? "★" : "" }}</b
                ><small>{{ id.slice(0, 6) }}</small
                ><small class="right">{{
                  result.items[id].scores[k].toFixed(4)
                }}</small>
              </div>
              <strong>{{ result.items[id].heading_path }}</strong>
              <p>{{ result.items[id].text }}</p>
              <div class="ranks">
                <span v-for="(_, m2) in modes"
                  >{{ m2 }} {{ result.items[id].ranks[m2] || "–" }}</span
                >
              </div>
            </button>
          </article>
        </div>
      </section></template
    >
    <template v-else>
      <select v-if="runs.length" v-model="run" @change="openReport">
        <option v-for="s in runs" :value="s">
          {{
            s.startsWith("dev")
              ? "开发集"
              : s.startsWith("fresh")
                ? "新增验证集"
                : "原测试集"
          }}
          · {{ s }}
        </option>
      </select>
      <p v-else>暂无评测记录</p>
      <template v-if="report">
        <p>
          <small
            >{{ report.config.device }} · {{ report.config.index }} · 重排
            {{ report.config.depth }} 条 ·
            {{
              report.config.generate
                ? "生成组 " +
                  report.config.generate +
                  " / " +
                  report.config.provider
                : "纯检索"
            }}
            · 峰值 {{ report.peak_mb }} MB</small
          >
        </p>
        <section v-if="report.comparison" class="panel summary">
          <b>AI 辅助评阅 · D 组</b>
          <p>
            完整答对 {{ report.comparison.correct }} /
            {{ report.stats.D.count }}（{{
              pct(report.comparison.accuracy)
            }}）　引用支持 {{ report.comparison.supported }} /
            {{ report.comparison.assertions }}（{{
              pct(report.comparison.support_rate)
            }}）
          </p>
          <small
            >本表按原文范围衡量检索。完整答对另按实际回答与所引证据核对。</small
          >
        </section>
        <div class="panel table">
          <table>
            <thead>
              <tr>
                <th>方法</th>
                <th>Hit@5</th>
                <th>Recall@5</th>
                <th>MRR@10</th>
                <th>多证据全中</th>
                <th>检索 P95</th>
                <th>重排 P95</th>
                <th>总 P95</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="(m, k) in modes">
                <td>{{ k }} · {{ m }}</td>
                <template v-for="s in [report.stats[k]]"
                  ><td>{{ s.hits }} / {{ s.count }}</td>
                  <td>
                    <b>{{ pct(s.recall) }}</b>
                  </td>
                  <td>{{ s.mrr }}</td>
                  <td>{{ s.multi }} / {{ s.count / 4 }}</td>
                  <td>{{ s.retrieval.p95 }} ms</td>
                  <td>{{ s.rerank ? s.rerank.p95 + " ms" : "—" }}</td>
                  <td>{{ s.e2e ? s.e2e.p95 + " ms" : "—" }}</td></template
                >
              </tr>
            </tbody>
          </table>
        </div>
        <div class="line toolbar">
          <strong>逐题记录 · {{ rows.length }}</strong
          ><select v-model="filter">
            <option v-for="(m, k) in modes" :value="k">{{ m }}</option></select
          ><label
            ><input type="checkbox" v-model="failed" />
            只看评阅未通过、缺证、拒答异常或生成错误</label
          >
        </div>
        <div class="panel list">
          <button v-for="x in rows" @click="detail = x">
            <small>{{ x.qid }}</small><span>{{ x.query }}</span
            ><b :class="{ bad: problem(x) }">{{
              x.answerable
                ? x.metrics[filter].groups.length +
                  " / " +
                  x.evidence_groups.length
                : "库外"
            }}</b
            ><ChevronRight />
          </button>
        </div> </template
    ></template>
    <footer>
      DocLens &nbsp; / &nbsp; 本地知识库 · {{ info.snapshot }}
      <a href="/docs" target="_blank">API 文档 <ExternalLink /></a>
    </footer>
  </main>
  <div
    class="shade"
    v-if="selected || detail"
    @click.self="selected = detail = null"
  >
    <aside>
      <button class="close" @click="selected = detail = null"><X /></button>
      <template v-if="selected"
        ><div v-if="tab !== 3" class="eyebrow"><FileText /> 本地快照</div>
        <h2>{{ selected.heading_path }}</h2>
        <div class="ranks" v-if="selected.ranks">
          <span v-for="(m, k) in modes"
            >{{ m }} {{ selected.ranks[k] || "–" }}</span
          >
        </div>
        <a :href="selected.url + '#' + selected.anchor" target="_blank"
          >打开官方小节 <ExternalLink
        /></a>
        <h4>检索片段</h4>
        <pre>{{ selected.text }}</pre>
        <details>
          <summary>查看原文块 · {{ blocks.length }}</summary>
          <div v-for="b in blocks">
            <small>{{ b.block_id }} {{ b.version }}</small>
            <pre>{{ b.text }}</pre>
          </div>
        </details></template
      >
      <template v-else
        ><div v-if="tab !== 3" class="eyebrow">
          {{ detail.qid }} · {{ detail.type }}
        </div>
        <h2>{{ detail.query }}</h2>
        <h4>参考要点与标注依据</h4>
        <div v-for="(p, i) in detail.expected_points">
          <p>{{ p }}</p>
          <details v-for="s in detail.evidence_groups[i]?.accepted_spans">
            <summary>{{ s.heading }}</summary>
            <pre>{{ s.quote }}</pre>
            <a :href="s.url" target="_blank">官方原文 ↗</a>
          </details>
        </div>
        <h4>实际回答</h4>
        <p v-if="report.comparison?.judgments?.[detail.qid]" class="tag">
          D 组 AI 评阅 ·
          {{
            report.comparison.judgments[detail.qid].correct ? "通过" : "未通过"
          }}　{{ report.comparison.judgments[detail.qid].note }}
        </p>
        <p v-if="!report.config.generate">本次仅评测检索</p>
        <div v-for="(o, k) in detail.outputs">
          <b>{{ k }} · {{ labels[o.status] }} · {{ o.method }}</b>
          <p>{{ o.answer }} {{ o.missing.join(" ") }}</p>
          <details v-for="c in o.citations">
            <summary>[{{ c.number }}] {{ c.heading_path }}</summary>
            <pre>{{ c.text }}</pre>
          </details>
          <small
            >{{ o.provider === "extract" ? "引用片段覆盖" : "上下文覆盖" }}
            {{ o.covered.length }} / {{ detail.evidence_groups.length }} ·
            {{ o.e2e }} ms</small
          >
        </div>
        <button class="primary" @click="compareCase">
          查看四列排名 <ArrowRight /></button
      ></template>
    </aside>
  </div>
</template>
