<h1>Dual-Mode Eldercare Agent</h1>

<p>
  <strong>Language / 语言:</strong>
  open one section below. GitHub renders these sections directly in the README.
</p>

<details open>
<summary><strong>中文</strong></summary>

<h2>项目简介</h2>

<p>
本项目是一个面向养老服务需求分析和小程序改造建议的 FastAPI + RAG 应用。
系统支持两个可切换 Agent 模式：
</p>

<ul>
  <li><strong>养老需求</strong>：基于清洗后的养老需求评论，归纳服务需求、照护痛点和政策/社区服务启示。</li>
  <li><strong>小程序改造</strong>：基于养老相关 APP 评论，将用户反馈转化为功能、交互、稳定性和服务流程改造任务。</li>
</ul>

<p>
前端由 <code>index.html</code>、<code>style.css</code> 和 <code>script.js</code> 提供；
后端通过 <code>/api/*</code> 暴露模式信息、检索、流式生成和模型状态。
向量检索使用火山方舟多模态 embedding endpoint，回答生成使用方舟 OpenAI-compatible 接口。
</p>

<h2>快速开始</h2>

<pre><code>python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
</code></pre>

<p>编辑 <code>.env</code>，填入自己的配置：</p>

<pre><code>ARK_API_KEY=your_api_key
ARK_BASE_URL=https://ark.cn-beijing.volces.com/api/v3
ARK_MODEL=your_chat_endpoint_id
ARK_MODEL_PRO=your_pro_endpoint_id_optional
ARK_EMBEDDING_MODEL=your_embedding_endpoint_id
ARK_EMBEDDING_ENDPOINT=https://ark.cn-beijing.volces.com/api/v3/embeddings/multimodal
</code></pre>

<h2>生成索引</h2>

<p>首次运行前需要用自己的方舟账号重建两个模式的 embedding 缓存：</p>

<pre><code>PYTHONPATH=. python3 scripts/rebuild_embedding_indexes.py
</code></pre>

<p>
该命令会在 <code>data/analysis/</code> 下生成本地缓存文件，例如
<code>*_embeddings.npy</code>、<code>*_metadata.jsonl</code> 和
<code>*_embedding_manifest.json</code>。这些文件已被 <code>.gitignore</code> 忽略。
</p>

<h2>运行应用</h2>

<pre><code>uvicorn app:app --host 127.0.0.1 --port 8000
</code></pre>

<p>然后打开 <code>http://127.0.0.1:8000</code>。</p>

<h2>测试</h2>

<pre><code>pytest
</code></pre>

<h2>安全边界</h2>

<p>
本应用只根据所给证据归纳养老服务需求和产品改造建议。
它不提供医疗诊断、法律意见、金融建议或投资建议。
</p>

</details>

<details>
<summary><strong>English</strong></summary>

<h2>Overview</h2>

<p>
This repository contains a FastAPI + RAG application for eldercare demand analysis
and eldercare app retrofit planning. It provides two switchable agent modes:
</p>

<ul>
  <li><strong>Eldercare Needs</strong>: summarizes service needs, care pain points, and community or policy implications from cleaned eldercare comments.</li>
  <li><strong>App Retrofit</strong>: converts app reviews into actionable product, interaction, reliability, and service-process improvements.</li>
</ul>

<p>
The browser UI is served from <code>index.html</code>, <code>style.css</code>, and
<code>script.js</code>. The backend exposes mode metadata, retrieval, streaming generation,
and model status through <code>/api/*</code>. Semantic retrieval uses Volcengine Ark
multimodal embeddings, and answer generation uses Ark's OpenAI-compatible API.
</p>

<h2>Quick Start</h2>

<pre><code>python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
</code></pre>

<p>Edit <code>.env</code> with your own Ark settings:</p>

<pre><code>ARK_API_KEY=your_api_key
ARK_BASE_URL=https://ark.cn-beijing.volces.com/api/v3
ARK_MODEL=your_chat_endpoint_id
ARK_MODEL_PRO=your_pro_endpoint_id_optional
ARK_EMBEDDING_MODEL=your_embedding_endpoint_id
ARK_EMBEDDING_ENDPOINT=https://ark.cn-beijing.volces.com/api/v3/embeddings/multimodal
</code></pre>

<h2>Build Indexes</h2>

<p>Before first use, rebuild the embedding caches with your own Ark account:</p>

<pre><code>PYTHONPATH=. python3 scripts/rebuild_embedding_indexes.py
</code></pre>

<p>
This creates local cache files under <code>data/analysis/</code>, including
<code>*_embeddings.npy</code>, <code>*_metadata.jsonl</code>, and
<code>*_embedding_manifest.json</code>. These generated files are ignored by Git.
</p>

<h2>Run</h2>

<pre><code>uvicorn app:app --host 127.0.0.1 --port 8000
</code></pre>

<p>Open <code>http://127.0.0.1:8000</code>.</p>

<h2>Tests</h2>

<pre><code>pytest
</code></pre>

<h2>Safety Scope</h2>

<p>
The application summarizes eldercare needs and product retrofit ideas from supplied evidence only.
It is not a medical, legal, financial, or investment advisor.
</p>

</details>
