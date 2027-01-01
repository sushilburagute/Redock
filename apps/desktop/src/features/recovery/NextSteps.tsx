/** What to do about a change that stopped partway. The service takes off each step once it's done. */
export function NextSteps({ steps }: { steps: string[] }) {
  if (!steps.length) return null
  return (
    <section aria-label="What to do next" className="mt-3 rounded-md border border-line bg-surface-2 px-3 py-2.5">
      <h2 className="type-section text-fg">What to do next</h2>
      {steps.length === 1 ? <p className="mt-1 type-body">{steps[0]}</p> : (
        <ol className="mt-1 list-decimal space-y-1 pl-5 type-body marker:text-fg-tertiary">
          {steps.map((step) => <li key={step}>{step}</li>)}
        </ol>
      )}
    </section>
  )
}
