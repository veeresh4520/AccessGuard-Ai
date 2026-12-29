# Frontend Architecture — AccessGuard AI (Phase 1.1)

## Technology Stack
- **Framework:** Next.js `15.5.31` (App Router, TypeScript strict mode)
- **Styling:** Tailwind CSS 3 with centralized warm cream + deep navy + green tokens (`#FCFCF6` bg, `#FFFFFF` card, `#F0F2E9` surface, `#E8EEE5` hover, `#D5DAD3` border, `#001E2B` text, `#5C6C75` muted, `#00684A` primary accent, `#00ED64` highlight; severity `#B42318`, `#C2410C`, `#A16207`, `#5C6C75`, verified `#00684A`)
- **Typography:** `Anton` (condensed uppercase hero display only), `Plus Jakarta Sans` (UI, body, nav, headings, forms), `JetBrains Mono` (code, logs, identifiers) via `next/font/google`
- **Icons & Motion:** `lucide-react`, `framer-motion` (with `<MotionConfig reducedMotion="user">`)
- **Code & Visualizations:** `@monaco-editor/react` (light theme, SSR-disabled dynamic import), `@xyflow/react` (React Flow light nodes), `recharts` (light tooltips)
- **Testing:** Vitest + React Testing Library + jsdom

## Route Structure
| Route | Data Source | Purpose |
| :--- | :--- | :--- |
| `/` | Live `/api/v1/health` + Preview snippet | Public landing page |
| `/login` | Live `POST /api/v1/auth/login` | Sign in (HttpOnly cookie, show/hide password) |
| `/register` | Live `POST /api/v1/auth/register` | Registration with live strength rules |
| `/dashboard` | Live projects/health/demo-task + Sample chart | Workspace overview |
| `/projects` | Live `GET/POST /api/v1/projects` | Grid/list project management, search, sort, modal |
| `/projects/import` | UI preview (disabled action) | GitHub URL & ZIP dropzone (Phase 2) |
| `/projects/[projectId]` | Live `GET /api/v1/projects/{id}` (or `sample` fixture) | Project overview workspace |
| `/audit` | Sample preview (React Flow) | 6-agent LangGraph workflow blueprint (Phase 5) |
| `/issues` | Sample preview | Filterable/sortable Issue Explorer |
| `/issues/[issueId]` | Sample preview (Monaco Editor) | Detailed issue view with highlighted lines |
| `/fixes` | Sample preview (Monaco DiffEditor) | Side-by-side / inline diff + copy + `.patch` download |
| `/architecture` | Sample preview (React Flow) | Interactive dependency graph + node inspector |
| `/simulations` | Sample preview | 8 hypothetical failure scenarios |
| `/ui-audit` | Sample preview | Desktop/mobile preview frames + accessibility findings |
| `/chat` | Static example (LLM disabled) | Repository AI Chat preview (Phase 12) |
| `/history` | Sample preview | Scan history table (Phase 6) |
| `/settings` | Live `/api/v1/auth/me` + roadmap cards | Profile & config info (no API keys in `localStorage`) |

## Real vs. Demonstration Data Separation
- **Real API modules:** `services/api-client.ts`, `auth-service.ts`, `project-service.ts`, `system-service.ts`, `task-service.ts`, `hooks/use-auth.tsx`.
- **Demonstration fixtures:** Strictly isolated in `lib/preview-data.ts` and always accompanied by `<PreviewBanner>` and explicit `Sample` / `Preview` labels. Real API failures never silently fall back to sample data.

## Accessibility & Responsiveness
- Responsive layouts down to `360px` (`overflow-x-hidden`, wrapped tables with `overflow-x-auto`, mobile drawer navigation).
- Keyboard support: Escape closes dialogs, mobile drawer, and user dropdown; `Ctrl+K` opens global Quick Search; visible `focus-visible:ring-2` indicators.
- Reduced motion respected in both CSS (`@media (prefers-reduced-motion: reduce)`) and Framer Motion (`<MotionConfig reducedMotion="user">`).
- Severity and status indicators pair colors with icons and text labels.
