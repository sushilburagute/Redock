import { Link } from 'react-router'
import { Frame } from '../components/Frame'

export const meta = () => [{ title: 'Page not found | Redock' }, { name: 'robots', content: 'noindex' }]

export default function Missing() {
  return (
    <Frame>
      <div className="mx-auto min-h-[60svh] max-w-[90rem] px-5 pt-14 pb-24 sm:px-8 lg:px-11 lg:pt-20">
        <h1 className="type-heading">There’s no page here</h1>
        <p className="mt-5 max-w-[34rem] type-lead text-fg-tertiary">
          The address may be mistyped, or the page has moved. Try the <Link to="/guide" className="text-fg underline decoration-line-strong underline-offset-4 hover:decoration-fg">guide</Link> or the <Link to="/" className="text-fg underline decoration-line-strong underline-offset-4 hover:decoration-fg">home page</Link>.
        </p>
      </div>
    </Frame>
  )
}
