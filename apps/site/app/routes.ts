import { index, route, type RouteConfig } from '@react-router/dev/routes'

export default [
  index('routes/home.tsx'),
  route('guide', 'routes/guide.tsx', { id: 'setup' }),
  route('guide/mac', 'routes/guide.tsx', { id: 'mac' }),
  route('guide/assistants', 'routes/guide.tsx', { id: 'assistants' }),
  route('download', 'routes/download.tsx'),
  route('privacy', 'routes/privacy.tsx'),
  route('*', 'routes/missing.tsx'),
] satisfies RouteConfig
