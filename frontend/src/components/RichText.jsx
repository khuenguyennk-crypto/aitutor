export default function RichText({text}) {
  const lines = (text || '').split('\n');
  const blocks = [];
  let table = [];
  let items = [];

  function flushList() {
    if (!items.length) return;
    blocks.push(
      <ul className="mb-1 ps-4" key={`l${blocks.length}`}>
        {items.map((item, index) => <li key={index}>{item}</li>)}
      </ul>
    );
    items = [];
  }

  function flushTable() {
    if (!table.length) return;
    const rows = table.filter((l) => !/^\|\s*-+/.test(l)).map((l) => l.split('|').slice(1, -1).map((c) => c.trim()));
    blocks.push(
      <table className="table table-sm table-bordered bg-white my-2" key={`t${blocks.length}`}>
        <thead><tr>{rows[0].map((c) => <th key={c}>{c}</th>)}</tr></thead>
        <tbody>
          {rows.slice(1).map((r, i) => <tr key={i}>{r.map((c, j) => <td key={j}>{c}</td>)}</tr>)}
        </tbody>
      </table>
    );
    table = [];
  }

  lines.forEach((line) => {
    const trimmed = line.trim();
    if (trimmed.startsWith('|')) {
      flushList();
      table.push(trimmed);
    } else if (trimmed.startsWith('- ')) {
      flushTable();
      items.push(trimmed.slice(2));
    } else {
      flushTable();
      flushList();
      blocks.push(<div key={`p${blocks.length}`}>{line || ' '}</div>);
    }
  });
  flushTable();
  flushList();
  return <>{blocks}</>;
}
