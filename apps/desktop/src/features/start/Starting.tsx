import { useEffect, useState } from 'react'
import icon from '../../assets/icon.svg'
import { Meter } from '../../components/Meter'

const LONG = 8000

/** Shown from the first moment until there is something to show. `began` is when, as the parts of the app take turns. */
export function Starting({ began }: { began: number }) {
  const [long, setLong] = useState(false)
  useEffect(() => {
    const timer = setTimeout(() => setLong(true), Math.max(0, began + LONG - Date.now()))
    return () => clearTimeout(timer)
  }, [began])
  return (
    <main className="grid min-h-0 flex-1 place-items-center pb-[9vh]">
      <div className="flex flex-col items-center">
        <img src={icon} alt="" width={72} height={72} draggable={false} />
        <div role="status" className="mt-5"><h1 className="type-ui text-fg-secondary">Starting Redock</h1></div>
        <Meter waiting className="mt-4" />
        <p role="status" className="mt-4 h-5 type-body text-fg-tertiary">{long && <span className="block animate-fade">Still starting. The first time can take longer.</span>}</p>
      </div>
    </main>
  )
}
