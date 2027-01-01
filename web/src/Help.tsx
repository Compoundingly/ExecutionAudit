import log from '../../examples/synthetic-own-log.csv?raw'
import { LABEL, MEANING, OUTCOMES } from './types'

const PROJECT = 'https://github.com/Compoundingly/ExecutionAudit'

/** For someone who opens the page for the first time. Shown until files are chosen. */
export function Help() {
  return (
    <section>
      <h2>How it works</h2>
      <ol>
        <li>Download your trades from the exchange.</li>
        <li>Add the order log that your own bot or program wrote, if you have one. Without it nothing is compared with a second source. You still see prices, fees and duplicates.</li>
        <li>Open a finding. It shows the original row of each file.</li>
      </ol>
      <details>
        <summary>Which files can I use?</summary>
        <ul>
          <li>Kraken: trades export, CSV</li>
          <li>Backpack: trades export from the website, CSV, or fills and order history as JSON from the API</li>
          <li>Hyperliquid: fills and order history as JSON from the public API</li>
          <li>Your own order log, CSV</li>
        </ul>
        <p>Choose all files together. Do not open and save them in a spreadsheet program before, because this can change numbers and times. To go on with an earlier analysis, choose its saved JSON result, its files and the new files together.</p>
      </details>
      <details>
        <summary>What does an own log look like?</summary>
        <p>One line for each order or fill, with at least the time, instrument, side, quantity and price. An order number of the exchange makes the links reliable. This shows a few of the possible columns, with invented data:</p>
        <pre>{SAMPLE}</pre>
        <p>Your columns can have other names. The app then asks what each one means.</p>
        <button className="second" onClick={saveExample}>Save an example log</button>
      </details>
      <details>
        <summary>What do the answers mean?</summary>
        <dl className="meanings">
          {OUTCOMES.map((outcome) => <div key={outcome}><dt>{LABEL[outcome]}</dt><dd>{MEANING[outcome]}</dd></div>)}
        </dl>
      </details>
      <details>
        <summary>What can it not tell me?</summary>
        <ul>
          <li>Whether a file is complete. Nothing is called missing until you state that the other file holds every record of a period.</li>
          <li>Whether the exchange is right, if you load files of the exchange only.</li>
          <li>Anything for tax or accounting. It has been tested mostly on invented records.</li>
        </ul>
      </details>
    </section>
  )
}

const SAMPLE = `record,time,instrument,side,quantity,price,order_id
fill,2026-01-05T09:00:01.300Z,SYN/USD,buy,2,100.50,SYNTHETIC-O1`

function saveExample() {
  const link = document.createElement('a')
  link.href = URL.createObjectURL(new Blob([log], { type: 'text/csv' }))
  link.download = 'synthetic-own-log.csv'
  link.click()
  setTimeout(() => URL.revokeObjectURL(link.href), 60_000)
}

/** The links open beside the page, because leaving it would drop the files. */
export function Footer({ version }: { version: string }) {
  const link = (path: string, text: string) => <a href={PROJECT + path} target="_blank" rel="noopener noreferrer">{text}</a>
  return (
    <footer>
      <p>{version && `Version ${version}. `}A preview, not a release. Free and open source.</p>
      <p>On GitHub, in a new tab: {link('/blob/main/docs/GUIDE.md', 'guide')}, {link('/blob/main/docs/evidence/NOT-VERIFIED.md', 'what is not proven')}, {link('/blob/main/docs/GUIDE.md#report-a-problem-without-sending-records', 'report a problem')}. Never send a file, a saved report or a picture of your result.</p>
    </footer>
  )
}
