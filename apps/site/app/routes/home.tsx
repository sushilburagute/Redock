import { Approval } from '../components/Approval'
import { Assistants } from '../components/Assistants'
import { Everything } from '../components/Everything'
import { History, Listen, Tidy } from '../components/Features'
import { Frame } from '../components/Frame'
import { Hero } from '../components/Hero'
import { LastCall } from '../components/LastCall'
import { describe } from '../lib/page'
import { newestRelease } from '../lib/release'
import type { Route } from './+types/home'

export const loader = () => newestRelease()

const DESCRIPTION = 'A free, open-source app for Windows and Mac that syncs, tidies and backs up an iPod Classic. You see every change first, and can undo it.'

export const meta: Route.MetaFunction = ({ loaderData }) => [
  ...describe('/', 'Redock: sync and tidy your iPod Classic', DESCRIPTION),
  {
    'script:ld+json': {
      '@context': 'https://schema.org',
      '@type': 'SoftwareApplication',
      name: 'Redock',
      description: DESCRIPTION,
      url: 'https://redock.sush.dev/',
      applicationCategory: 'MultimediaApplication',
      operatingSystem: 'Windows 11, macOS 13.3 or later',
      softwareVersion: loaderData?.version,
      license: 'https://www.gnu.org/licenses/gpl-3.0.html',
      offers: { '@type': 'Offer', price: 0, priceCurrency: 'USD' },
      author: { '@type': 'Person', name: 'Sushil Buragute', url: 'https://sush.dev' },
    },
  },
]

export default function Home({ loaderData }: Route.ComponentProps) {
  return (
    <Frame>
      <Hero release={loaderData} />
      <Approval />
      <Tidy />
      <Listen />
      <History />
      <Assistants />
      <Everything />
      <LastCall release={loaderData} />
    </Frame>
  )
}
