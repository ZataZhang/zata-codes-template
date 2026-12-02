# 前端架构

本仓库包含两个独立的前端项目，它们都通过 HTTP 接口调用 `src/backend/api/` 暴露的后端能力，但服务不同场景：

- `frontend-admin/`：管理平台（Admin Dashboard），面向已登录的管理员/用户。
- `frontend-public/`：前台官网（Marketing + App Shell），面向访客和已登录的最终用户。

两者都是浏览器端客户端架构，不属于后端四层 Clean Architecture 的内部依赖图。

## 定位

- `frontend-admin/` 与 `frontend-public/` 是系统边界外的 Web 客户端。
- 它们通过 HTTP 接口调用 `src/backend/api/` 暴露的后端能力。
- 它们负责页面渲染、路由跳转、会话恢复和交互反馈，不承载后端用例编排。
- 两个项目独立构建、独立部署，彼此不共享源码（避免隐式耦合）。

## 双前端关系

```mermaid
flowchart LR
    subgraph Public["frontend-public/ 前台官网"]
        P_HOME["/ 首页"]
        P_LOGIN["/login"]
        P_REGISTER["/register"]
        P_DASHBOARD["/app/dashboard"]
    end

    subgraph Admin["frontend-admin/ 管理平台"]
        A_LOGIN["/login"]
        A_DASHBOARD["/dashboard"]
        A_SETTINGS["/settings"]
    end

    Public -->|HTTP| Backend["src/backend/api/"]
    Admin -->|HTTP /api/*| Backend
```

- `frontend-public/` 是面向访客的默认入口，承载官网、注册、登录和轻量应用壳。
- `frontend-admin/` 是登录后的管理后台，通过 Nginx `/api/*` 代理或直接请求后端。
- 前台和后台分别使用 `session_id` 与 `admin_session_id` 会话 Cookie。访问受保护的样板页时，应在对应前端登录。详见[认证与会话](authentication.md)。

## `frontend-admin/` 内部架构图

```mermaid
flowchart TD
    Browser["Browser"] --> Entry["src/main.tsx"]
    Entry --> AppRoot["src/app.tsx"]
    AppRoot --> Router["TanStack Router"]
    AppRoot --> SessionProvider["src/auth/SessionProvider.tsx"]
    AppRoot --> MainApp["src/main-app.tsx"]
    AppRoot --> Feedback["src/components/ui/sonner.tsx"]

    MainApp --> LoginRoute["/login"]
    MainApp --> ProtectedRoute["受保护路由"]
    ProtectedRoute --> RouteGuard["src/auth/RequireSession.tsx"]
    RouteGuard --> DashboardPage["src/pages/dashboard-page.tsx"]
    MainApp --> LoginPage["src/pages/login-page.tsx"]

    DashboardPage --> LayoutShell["src/components/\napp-sidebar · site-header · ui/*"]
    LoginPage --> SessionProvider
    RouteGuard --> SessionProvider

    SessionProvider --> SessionStore["src/lib/auth/sessionStore.ts"]
    SessionProvider --> AuthApi["src/api/auth.ts"]
    AuthApi --> ApiClient["src/api/client.ts"]
    AuthApi --> ApiTypes["src/api/types.ts"]
    ApiClient --> Backend["src/backend/api/ HTTP API"]
```

## `frontend-public/` 内部架构图

```mermaid
flowchart TD
    Browser["Browser"] --> App["app/layout.tsx"]
    App --> MarketingRoutes["app/(marketing)/layout.tsx"]
    App --> AuthRoutes["app/(auth)/layout.tsx"]
    App --> AppRoutes["app/(app)/layout.tsx"]
    AppRoutes --> Session["lib/api/auth.ts"]
    Session --> ApiClient["lib/api/client.ts"]
    ApiClient --> Backend["src/backend/api/ HTTP API"]
    AppRoutes --> Shell["components/layout/app-shell.tsx"]
    Shell --> Pages["/app/dashboard · /app/agents · /app/settings"]
```

## `frontend-admin/` 模块职责

### 应用入口层

路径：

- `src/main.tsx`
- `src/app.tsx`
- `src/main-app.tsx`

职责：

- 挂载 React 应用
- 组装 Router、Provider 与全局提示组件
- 定义页面路由、懒加载和主布局壳

### 认证与会话层

路径：

- `src/auth/SessionProvider.tsx`
- `src/auth/RequireSession.tsx`
- `src/lib/auth/sessionStore.ts`

职责：

- 恢复当前会话
- 暴露登录、登出与鉴权状态
- 在受保护路由前执行访问控制

### 页面层

路径：

- `src/pages/`
- `src/hooks/`

职责：

- 组织页面级交互
- 处理页面状态、加载态和错误态
- 连接认证层与共享组件层

### 共享组件层

路径：

- `src/components/`
- `src/components/ui/`

职责：

- 提供布局壳、导航组件和基础 UI 原语
- 复用视觉和交互模式
- 避免直接承担接口调用与会话编排

两端的基础 `Button` 都提供默认、悬停、键盘焦点、按下、加载和禁用状态。按下时降低亮度，并在用户允许动效时轻微缩小。
原生按钮可通过 `loading` 绑定异步操作状态，组件会保留按钮文字、显示加载图标、设置 `aria-busy` 并禁用按钮。
`asChild` 用法沿用子元素的交互语义，适用于需要按钮外观的链接。

### API 适配层

路径：

- `src/api/client.ts`
- `src/api/auth.ts`
- `src/api/types.ts`

职责：

- 封装 HTTP 请求和响应解析
- 统一错误处理
- 为页面和认证逻辑提供稳定的接口调用入口

## `frontend-public/` 模块职责

### 应用入口层

路径：

- `app/layout.tsx`
- `app/(marketing)/layout.tsx`、`app/(auth)/layout.tsx`、`app/(app)/layout.tsx`

职责：

- 挂载 Next.js App Router
- 提供主题、会话等全局 Provider
- 区分 marketing 页面与 app 页面

### 认证与会话层

路径：

- `lib/api/auth.ts`
- `lib/api/client.ts`

职责：

- 维护当前用户会话
- 提供受保护布局（app 路由默认需要登录）
- 统一 API 基础地址与错误处理

### 页面与组件层

路径：

- `app/(marketing)/`：首页、功能、定价等落地页
- `app/(app)/app/`：dashboard、agents、settings 等登录后页面
- `components/ui/`：shadcn/ui 组件
- `components/`：项目级业务组件

### 前台样板页（UI References）

C 类配置页的参考实现是 `frontend-public/app/(app)/app/settings/page.tsx`。在前台登录后打开 `/app/settings`，可查看顶栏标题、居中单栏、账号信息分节和退出登录操作。A 类列表和 B 类分栏工作台将在各自首个通过验收的业务页交付后登记。

复用入口如下，路径均相对 `frontend-public/`。

- 主题与页面外壳见 `app/globals.css`、`components/layout/app-shell.tsx`。常规页面容器见 `components/layout/app-page-content.tsx`，顶栏右侧插槽见 `components/layout/page-header-context.tsx`。
- 分段切换和空态优先复用 `components/ui/tabs.tsx` 的 `Tabs` 系列组件和 `components/shared/empty-state.tsx` 的 `EmptyState`。

### API 适配层

路径：

- `lib/api/client.ts`

职责：

- 封装 axios 或 fetch 请求
- 根据环境变量 `API_BASE_URL` 指向正确后端地址
- 处理 401 等全局错误

## 与后端四层的边界

```mermaid
flowchart LR
    FrontendPublic["frontend-public/ Web Client"] -->|HTTP| Apps["src/backend/api/"]
    FrontendAdmin["frontend-admin/ Web Client"] -->|HTTP /api/*| Apps
    Apps --> Core["src/backend/core/"]
    Core --> Capabilities["src/backend/engines/"]
    Core --> Infrastructure["src/backend/infrastructure/"]
    Capabilities --> Infrastructure
```

这表示：

- 前端只依赖后端暴露的接口契约，不依赖后端 Python 模块。
- 后端内部如何在 `src/backend/api/`、`src/backend/core/`、`src/backend/engines/`、`src/backend/infrastructure/` 之间拆分，对前端来说应是透明的。
- 如果后续前端规模扩大，可以继续在本文档下增加路由图、状态图和组件边界约束。

## 部署与代理

- `frontend-admin/` 生产镜像使用 Nginx 托管静态产物，`/api/*` 代理到后端服务。
- `frontend-public/` 生产镜像使用 Next.js standalone 模式，构建时通过 Docker build arg `API_BASE_URL` 固化后端代理地址；运行时修改同名环境变量不会改写既有 standalone 产物。
- 本地 `docker compose up` 会同时启动 `zata-codes-template-admin`（端口 5173）和 `zata-codes-template-public`（端口 3000）。
- Dokploy / VPS 生产环境通过不同 Host rule 路由：
  - `${DOMAIN}` → public
  - `admin.${DOMAIN}` → admin
