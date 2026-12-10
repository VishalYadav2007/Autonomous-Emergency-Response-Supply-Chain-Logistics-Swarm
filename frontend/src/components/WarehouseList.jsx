import { memo } from 'react'
import { ITEM_LABEL } from '../format'

export default memo(function WarehouseList({ warehouses }) {
  return (
    <section aria-labelledby="warehouses-heading">
      <h3 id="warehouses-heading">Karnataka regional warehouses</h3>
      <ul className="warehouses">
        {warehouses.map((w) => (
          <li key={w.id} className="wh-card">
            <div className="wh-head">
              <strong>{w.name}</strong>
              <span className="code">{w.district}</span>
            </div>
            <div className="wh-items">
              {Object.entries(w.inventory).map(([k, info]) => {
                const pct = info.total > 0 ? Math.round((info.available / info.total) * 100) : 0
                return (
                  <div key={k} className="wh-item">
                    <div className="camp-row">
                      <span>{ITEM_LABEL[k] || info.label}</span>
                      <span className="num">{info.available} free ({info.reserved} rsv)</span>
                    </div>
                    <div className="bar" role="img" aria-label={`${info.available} of ${info.total} ${info.label} available`}>
                      <span style={{ width: `${pct}%` }} className={pct < 25 ? 'full' : pct < 50 ? 'high' : ''} />
                    </div>
                  </div>
                )
              })}
            </div>
          </li>
        ))}
      </ul>
    </section>
  )
})
