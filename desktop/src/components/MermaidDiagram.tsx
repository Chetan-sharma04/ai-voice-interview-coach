import { useEffect, useId, useState } from 'react';
import mermaid from 'mermaid';

mermaid.initialize({
  startOnLoad: false,
  theme: 'dark',
  securityLevel: 'strict',
  flowchart: { curve: 'basis' },
});

interface MermaidDiagramProps {
  chart: string;
}

export function MermaidDiagram({ chart }: MermaidDiagramProps) {
  const uid = useId().replace(/[^a-zA-Z0-9]/g, '');
  const [svg, setSvg] = useState<string>('');
  const [error, setError] = useState<string | null>(null);
  const [showRaw, setShowRaw] = useState(false);

  useEffect(() => {
    let active = true;
    const trimmed = chart.trim();
    if (!trimmed) return;

    mermaid
      .render(`mermaid_${uid}`, trimmed)
      .then((result) => {
        if (active) {
          setSvg(result.svg);
          setError(null);
        }
      })
      .catch((err) => {
        if (active) {
          setError(err instanceof Error ? err.message : 'Invalid Mermaid syntax');
          setSvg('');
        }
      });

    return () => {
      active = false;
    };
  }, [chart, uid]);

  return (
    <div className="stack-sm">
      <div className="row-between">
        <span className="pill pill-indigo">Mermaid Architecture Diagram</span>
        <button
          type="button"
          className="btn btn-sm"
          onClick={() => setShowRaw((prev) => !prev)}
        >
          {showRaw ? 'View Rendered' : 'View Mermaid Source'}
        </button>
      </div>

      {showRaw || error ? (
        <div className="code-box">
          <div className="code-box-head">
            <span>mermaid</span>
            {error && <span className="pill pill-amber">Fallback source ({error})</span>}
          </div>
          <pre>{chart}</pre>
        </div>
      ) : (
        <div
          className="mermaid-wrap"
          dangerouslySetInnerHTML={{ __html: svg }}
        />
      )}
    </div>
  );
}
