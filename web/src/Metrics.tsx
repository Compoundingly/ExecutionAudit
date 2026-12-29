import { COMPARISON, type Content, type FillMetric } from './types'

const Missing = ({ needs }: { needs: string }) => <><td data-label="Value">not available</td><td data-label="Basis">Needs {needs}.</td></>

type Named = { instrument: string; account: string; system_order_type?: string }

export function Metrics({ metrics }: { metrics: Content['metrics'] }) {
  const { fill_rate, slippage, timing, market_benchmark } = metrics.orders
  const accounts = new Set([...metrics.venue_fills, ...metrics.system_fills, ...metrics.own_fills].map((row) => row.account))
  const named = (row: Named) => [row.instrument, accounts.size > 1 && row.account, row.system_order_type].filter(Boolean).join(', ')
  const waits = [['Sending to first fill', timing.sent_time_to_first_fill], ['Decision to first fill', timing.decision_time_to_first_fill]] as const
  return (
    <section>
      <h2>Metrics</h2>
      <Fills title="Venue fills" rows={metrics.venue_fills} named={named} />
      <Fills title="Venue fills from system orders, shown apart" rows={metrics.system_fills} named={named} />
      <Fills title="Own log fills" rows={metrics.own_fills} named={named} />
      <h3>Orders</h3>
      <table className="wide">
        <thead><tr><th>Metric</th><th>Value</th><th>Basis</th></tr></thead>
        <tbody>
          {'needs' in fill_rate ? <tr><td>Fill rate</td><Missing needs={fill_rate.needs as string} /></tr>
            : Object.entries(fill_rate).flatMap(([comparison, rows]) => rows.map((r) => (
              <tr key={comparison + named(r)}><td>Fill rate, {named(r)}</td><td data-label="Value">{r.rate ?? 'not available'}</td>
                <td data-label="Basis">{COMPARISON[comparison]!.title}, {r.orders} orders, {r.executed} of {r.ordered}</td></tr>)))}
          {'needs' in slippage ? <tr><td>Slippage</td><Missing needs={slippage.needs} /></tr>
            : slippage.map((r) => <tr key={named(r)}><td>Slippage, {named(r)}</td><td data-label="Value">{r.basis_points} basis points</td>
              <td data-label="Basis">{r.orders} orders, cost {r.cost_in_quote_currency} in the quote currency. Positive is worse than the decision price.</td></tr>)}
          {metrics.orders.slippage_left_out.map((r) => (
            <tr key={named(r) + r.reason}><td>Slippage, left out, {named(r)}</td><td data-label="Value">{r.orders} {r.orders === 1 ? 'order' : 'orders'}</td>
              <td data-label="Basis">{r.reason} {r.records.slice(0, 10).map(([file, row]) => `File ${file}, row ${row}`).join('; ')}{r.records.length > 10 && ` and ${r.records.length - 10} more`}.</td></tr>))}
          {waits.map(([label, wait]) => (
            <tr key={label}><td>{label}</td>
              {wait.available ? <><td data-label="Value">{wait.milliseconds.median} ms median</td><td data-label="Basis">{wait.orders} orders, {wait.milliseconds.smallest} to {wait.milliseconds.largest} ms, between two clocks</td></>
                : <Missing needs={wait.needs} />}</tr>))}
          <tr><td>Cost against a market benchmark</td><Missing needs={market_benchmark.needs} /></tr>
        </tbody>
      </table>
      <p className="hint">With an even number of orders, the median is the point halfway between the two middle times.</p>
    </section>
  )
}

function Fills({ title, rows, named }: { title: string; rows: FillMetric[]; named: (row: Named) => string }) {
  if (!rows.length) return null
  return (
    <>
      <h3>{title}</h3>
      <table className="wide">
        <thead><tr><th>Instrument</th><th>Side</th><th>Fills</th><th>Quantity</th><th>Average price</th><th>Value</th><th>Fees of both sides</th></tr></thead>
        <tbody>
          {rows.flatMap((row) => (['buy', 'sell'] as const).filter((side) => row[side]).map((side, index) => (
            <tr key={named(row) + side}>
              <td>{named(row)}</td><td data-label="Side">{side}</td><td data-label="Fills">{row[side]!.fills}</td><td data-label="Quantity">{row[side]!.quantity}</td>
              <td data-label="Average price">{row[side]!.average_price}</td><td data-label="Value">{row[side]!.notional}</td>
              <td data-label="Fees of both sides">{index === 0 && (row.fees.by_currency.map((f) => `${f.amount} ${f.currency ?? '(currency not in the file)'}`).join(', ') || 'not available')}
                {index === 0 && row.fees.by_currency.length > 0 && row.fees.fills_without_fee > 0 && `, without ${row.fees.fills_without_fee} fills that give no fee`}</td>
            </tr>
          )))}
        </tbody>
      </table>
    </>
  )
}
