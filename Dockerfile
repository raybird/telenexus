# ==========================================
# Stage 1: Builder (Compilers & Build Tools)
# ==========================================
FROM node:22-slim AS builder

WORKDIR /app

# 安裝建置依賴 (僅在建置階段存在)
RUN apt-get update && apt-get install -y --no-install-recommends \
  python3 make g++ python3-pip \
  && rm -rf /var/lib/apt/lists/*

COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

# ==========================================
# Stage 2: Base (dev 與正式映像共用的執行環境)
# ==========================================
FROM node:22-slim AS base

WORKDIR /app

# 這兩個 ARG 必須宣告在本 stage 的第一個 RUN 之前:ARG 之後的每個 RUN 都隱含使用它,
# 值不同就 cache miss。release.yml 每次發版傳入不同的 APP_BUILD_TIME,
# 系統套件、未釘版的全域 CLI 與 Chrome 因此每版重裝,而不是由 CI 快取決定新舊。
ARG APP_GIT_SHA=unknown
ARG APP_BUILD_TIME=unknown

ENV HOME=/home/node

# 安裝執行時依賴
# 保留 python3 (許多 MCP 需要), curl/jq/bash (工具與除錯)
# make/g++ 供 better-sqlite3 等原生 addon 編譯 (Memoria 需要)
RUN apt-get update && apt-get install -y --no-install-recommends \
  python3 python3-venv curl jq bash git unzip util-linux ripgrep \
  make g++ \
  gosu \
  libglib2.0-0 libnss3 libatk1.0-0 libatk-bridge2.0-0 libdbus-1-3 libcups2 \
  libxkbcommon0 libasound2 libgbm1 libcairo2 libpango-1.0-0 \
  libxcomposite1 libxdamage1 libxfixes3 libxrandr2 libatspi2.0-0 \
  fonts-ipafont-gothic fonts-wqy-zenhei fonts-thai-tlwg fonts-kacst fonts-freefont-ttf libxss1 \
  && rm -rf /var/lib/apt/lists/*

# 依賴清單維持在全域 CLI 之前:不帶 build args 的本機建置下,
# package.json 一有變動,後面的全域 CLI 與 Chrome 就會重裝。
COPY package.json package-lock.json ./

# Install uv (確保 uvx 可用，這是 MCP 必需的)
# 安裝到 /usr/local/bin，讓非 root 的 node 使用者也能取用 (PATH 已含此目錄)
ENV UV_INSTALL_DIR=/usr/local/bin
RUN curl -LsSf https://astral.sh/uv/install.sh | sh

# Install global CLI tools (含 pnpm，Memoria 使用)
RUN npm install -g pnpm opencode-ai@1.18.34 \
  && npm cache clean --force

# 2026-10-04：網頁閱讀後端使用獨立固定 binary。
RUN npm install --prefix /usr/local/lib/telenexus/browser --save-exact chrome-devtools-mcp@1.10.1 \
  && npm cache clean --force
RUN curl -fL --retry 2 -o /tmp/telenexus-chrome.zip \
      https://storage.googleapis.com/chrome-for-testing-public/154.0.8037.92/linux64/chrome-linux64.zip \
  && printf '%s  %s\n' ff43322f335e436b2f4dcdfeeec5db032299e335a7e8c1c618b326e100ce8732 /tmp/telenexus-chrome.zip | sha256sum -c - \
  && mkdir -p /opt/telenexus/chrome \
  && unzip -q /tmp/telenexus-chrome.zip -d /opt/telenexus/chrome \
  && rm /tmp/telenexus-chrome.zip
COPY scripts/browser-mcp-launcher.mjs /usr/local/lib/telenexus/browser-mcp-launcher.mjs
# 2026-11-12：JS 正文先用 Moli 讀取，讀不到才開 Chrome（issue 0024）。
# 只經由 telenexus-moli-fetch 呼叫，不放進 PATH；映像已有它需要的函式庫。
RUN curl -fL --retry 2 -o /tmp/moli.tar.gz \
      https://github.com/lexmount/moli/releases/download/v1.1.23/moli-x86_64-unknown-linux-gnu.tar.gz \
  && printf '%s  %s\n' df360c04e567ce2e56a8391a03dc677d794465848b5821f944d2de10f3f1f430 /tmp/moli.tar.gz | sha256sum -c - \
  && mkdir -p /opt/telenexus/moli \
  && tar -xzf /tmp/moli.tar.gz -C /opt/telenexus/moli \
  && rm /tmp/moli.tar.gz
COPY scripts/moli-fetch.sh /usr/local/bin/telenexus-moli-fetch
# 2026-12-02：記憶與排程 CLI 的包裝命令，技能文件只用它們，任何 cwd 都能執行（issue 0032）。
COPY scripts/telenexus-memory.sh /usr/local/bin/telenexus-memory
COPY scripts/telenexus-scheduler.sh /usr/local/bin/telenexus-scheduler
# 2026-11-17：模型面板按需開 Cloudflare Quick Tunnel（issue 0030），只有 tunnel-manager 服務會執行它。
RUN curl -fL --retry 2 -o /tmp/cloudflared \
      https://github.com/cloudflare/cloudflared/releases/download/2026.11.0/cloudflared-linux-amd64 \
  && printf '%s  %s\n' 51f7c68b57ed7269164075d7e789efce5b59355982f06392deeb037d982a51fd /tmp/cloudflared | sha256sum -c - \
  && install -m 0755 /tmp/cloudflared /usr/local/bin/cloudflared \
  && rm /tmp/cloudflared

# ==========================================
# 非 root 執行：以 root 啟動 entrypoint，runtime 依 PUID/PGID 對齊 node 使用者後
# gosu 降權執行。預建映像 (GHCR) 因此可在任意 host 帳號下使用，
# bind mount 寫出的檔案在 host 上即為該帳號所有，不以 root 污染 workspace/data。
# ==========================================
COPY scripts/docker-entrypoint.sh /usr/local/bin/docker-entrypoint.sh
RUN chmod +x /usr/local/bin/docker-entrypoint.sh

ENTRYPOINT ["/usr/local/bin/docker-entrypoint.sh"]

# ==========================================
# Stage 3: Dev (以原始碼執行,搭配 docker-compose.dev.yml)
# ==========================================
# 原始碼不進映像,由 compose 掛載 src/ 後以 tsx watch 執行;改依賴時重建本 stage。
# 必須排在正式 stage 之前:不指定 target 的建置取最後一個 stage。
FROM base AS dev

# 含 devDependencies (tsx)
RUN npm ci && npm cache clean --force

RUN mkdir -p \
      /app/data /app/workspace \
      /home/node/.config/opencode/skills \
      /home/node/.local/share/opencode \
  && chown -R node:node /app /home/node

CMD ["npm", "run", "dev"]

# ==========================================
# Stage 4: Runtime (Production Environment)
# ==========================================
# 必須維持在最後:release.yml 與 docker-compose.yml 都不指定 target。
FROM base

# 供下方的 ENV 使用;每個 stage 各自宣告,不依賴從 base 繼承。
ARG APP_GIT_SHA=unknown
ARG APP_BUILD_TIME=unknown

# Production dependencies only. Builder node_modules includes devDependencies.
RUN npm ci --omit=dev && npm cache clean --force

# 從 Builder 階段複製編譯好的檔案
COPY --from=builder /app/dist ./dist

# 複製 workspace 和腳本
COPY workspace ./workspace
COPY --from=builder /app/scripts ./scripts
COPY debug-container.sh ./
RUN chmod +x debug-container.sh

ENV NODE_ENV=production
ENV APP_PROJECT_DIR=/app
ENV APP_GIT_SHA=$APP_GIT_SHA
ENV APP_BUILD_TIME=$APP_BUILD_TIME

# 預先建立 opencode 全域設定與認證目錄並交給 node 持有；
# 這些路徑掛載 named volume 時會以 node 的 ownership 初始化。
RUN mkdir -p \
      /app/data /app/workspace \
      /home/node/.config/opencode/skills \
      /home/node/.local/share/opencode \
  && chown -R node:node /app /home/node

CMD ["npm", "start"]
