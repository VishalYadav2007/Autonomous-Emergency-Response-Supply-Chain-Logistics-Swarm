export default function MapLegend() {
  return (
    <div className="legend" aria-label="Map legend">
      <span><i className="lg-road" />Open road</span>
      <span><i className="lg-closed" />Closed road</span>
      <span><i className="lg-unit" />Unit route</span>
      <span><i className="lg-evac" />Evacuation</span>
      <span><i className="lg-supply" />Supply convoy</span>
      <span><i className="lg-reroute" />Rerouted</span>
      <span><i className="lg-hub" />Warehouse</span>
    </div>
  )
}
