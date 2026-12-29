# 管理平台前端

后台登录后默认进入用户管理（`/users`），`/settings` 进入外观设置。项目使用 Vite、React、TanStack Router、Tailwind CSS 和 shadcn/ui。
第三方代码的许可与版权声明见 [LICENSE](LICENSE)。

## 技术栈

- **构建工具**：Vite
- **框架**：React 19
- **路由**：TanStack Router（文件即路由）
- **样式**：Tailwind CSS v4
- **组件库**：shadcn/ui
- **状态管理**：Zustand
- **HTTP 客户端**：axios
- **表单**：React Hook Form + Zod

## 本地开发

```bash
# 安装依赖
pnpm install

# 启动开发服务器（默认端口 5173）
pnpm dev
```

开发服务器启动后访问 `http://localhost:5173`。

## 构建生产产物

```bash
pnpm build
```

产物输出到 `dist/` 目录，由根目录 `frontend-admin/Dockerfile` 中的 Nginx 镜像托管。

## 项目结构

```text
frontend-admin/
├── src/
│   ├── api/          # HTTP 客户端与认证 API
│   ├── stores/       # 会话状态
│   ├── components/   # 共享组件与 shadcn/ui
│   ├── features/     # 按业务领域组织的页面模块
│   ├── hooks/        # React hooks
│   ├── lib/          # 工具函数与配置
│   ├── routes/       # 文件路由与访问控制
│   └── main.tsx      # 应用入口
├── index.html
├── vite.config.ts
└── Dockerfile
```

## 与后端的集成

- 开发时，Vite 将 `/api/*` 代理到 `http://localhost:8000`。
- 生产 Compose 环境中，Nginx 从 `BACKEND_UPSTREAM` 读取专属后端网络别名，再将 `/api/*` 代理到该地址；Dokploy 和 VPS 栈按 Compose 项目名生成该别名。
- 认证使用后端签发的 HTTP-only `admin_session_id` cookie。

## 容器化

```bash
docker build -t zata-codes-template-admin -f Dockerfile .
```

镜像基于 Nginx 托管静态产物，端口 `80`。
