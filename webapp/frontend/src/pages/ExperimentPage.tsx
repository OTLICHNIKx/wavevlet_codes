import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import type { Data, Layout } from "plotly.js";

import { api } from "../api";
import { normalizePlotly, PlotlyChart } from "../PlotlyChart";
import type { Experiment, PlotSeries, ResultSchema } from "../types";

const METRIC_LABELS: Record<string, string> = {
  frame_error_rate: "FER",
  ber: "BER",
  pessimistic_ber: "Пессимистический BER",
  ber_on_success: "BER успешных декодирований",
  failure_rate: "Доля отказов",
  miscorrection_rate: "Доля ошибочных решений",
  conditional_miscorrection_rate: "Ошибки среди успешных решений",
  average_decoding_time_ms: "Среднее время, мс",
  avg_time_ms: "Среднее время, мс",
  codeword_error_rate: "Ошибка кодового слова",
  ambiguous_rate: "Неоднозначные решения",
};

const metricLabel = (name: string) => (
  METRIC_LABELS[name]
  || name.replaceAll("_", " ").replace(/^./, letter => letter.toUpperCase())
);

const SOURCE_LABELS: Record<string, string> = {
  local: "Локальный расчёт",
  imported_csv: "Импортирован (CSV)",
  imported_package: "Импортирован (package)",
};

const CHANNEL_LABELS: Record<string, string> = {
  awgn: "AWGN",
  rayleigh: "Rayleigh",
  rayleigh_awgn: "Rayleigh + AWGN",
  sinusoidal: "Sinusoidal",
};

const channelLabel = (name: string) => CHANNEL_LABELS[name] ?? name;

const decoderLabel = (name: string) => ({
  syndrome: "Syndrome",
  chase: "Chase",
  hard_mld: "Hard MLD",
  soft_mld: "Soft MLD",
  turbo_iterative: "Log-MAP",
}[name] || name);

const codeLabel = (name: string) => {
  const dimensions = name.match(/(\d+)[_x](\d+)/);
  const size = dimensions ? ` ${dimensions[1]}×${dimensions[2]}` : "";
  if (name.startsWith("wavelet")) return `Wavelet${size}`;
  if (name.startsWith("bch_derived")) return `BCH-derived${size}`;
  if (name.startsWith("bch")) return `BCH${size}`;
  if (name.startsWith("goppa_derived")) return `Goppa-derived${size}`;
  if (name.startsWith("ldpc")) return `LDPC${size}`;
  if (name.startsWith("reed_solomon_binary")) return `Generalized Reed–Solomon (binary)${size}`;
  if (name.startsWith("turbo")) return `Turbo${size}`;
  return name;
};

export function ExperimentPage() {
  const { id = "" } = useParams();
  const plotRef = useRef<{ el: HTMLElement } | null>(null);
  const logRef = useRef<HTMLPreElement | null>(null);
  const activePlot = useRef<AbortController | null>(null);
  const [experiment, setExperiment] = useState<Experiment | null>(null);
  const [logs, setLogs] = useState<string[]>([]);
  const [schema, setSchema] = useState<ResultSchema | null>(null);
  const [series, setSeries] = useState<PlotSeries[]>([]);
  const [metric, setMetric] = useState("frame_error_rate");
  const [selectedCodes, setSelectedCodes] = useState<string[]>([]);
  const [selectedDecoders, setSelectedDecoders] = useState<string[]>([]);
  const [selectedChannel, setSelectedChannel] = useState("");
  const [plotType, setPlotType] = useState<"line" | "scatter" | "bar">("line");
  const [graphShown, setGraphShown] = useState(false);
  const [plotLoading, setPlotLoading] = useState(false);
  const [plotError, setPlotError] = useState("");
  const [logScale, setLogScale] = useState(true);
  const [zeroMode, setZeroMode] = useState("floor");
  const [tab, setTab] = useState<"process" | "plots" | "data">("process");
  const [rows, setRows] = useState<Record<string, unknown>[]>([]);
  const [actionMessage, setActionMessage] = useState("");

  useEffect(() => {
    setGraphShown(false);
    setPlotLoading(false);
    setPlotError("");
    setSchema(null);
    api.experiment(id).then(experimentData => {
      setExperiment(experimentData);
      if (experimentData.source !== "local") {
        setTab("plots");
      }
    });
    api.logs(id).then(data => setLogs(data.lines));
    return () => activePlot.current?.abort();
  }, [id]);

  useEffect(() => {
    if (!experiment || ["completed", "failed", "cancelled", "interrupted"].includes(experiment.status)) {
      return;
    }
    const refresh = () => api.logs(id).then(data => setLogs(data.lines));
    const timer = window.setInterval(refresh, 700);
    return () => window.clearInterval(timer);
  }, [experiment?.status, id]);

  useEffect(() => {
    if (logRef.current) logRef.current.scrollTop = logRef.current.scrollHeight;
  }, [logs]);

  useEffect(() => {
    if (!id) return;
    const source = new EventSource(`/api/experiments/${id}/events`);
    source.onmessage = event => setExperiment(JSON.parse(event.data));
    return () => source.close();
  }, [id]);

  useEffect(() => {
    if (experiment?.id !== id || experiment.status !== "completed") return;
    let active = true;
    api.resultSchema(id).then(result => {
      if (!active) return;
      setSchema(result);
      setSelectedCodes(result.codes);
      setSelectedDecoders(result.decoders);
      setSelectedChannel(result.channels[0] ?? "");
    });
    api.resultData(id).then(data => { if (active) setRows(data.rows); });
    setTab(current => current === "process" ? "plots" : current);
    return () => { active = false; };
  }, [experiment?.id, experiment?.status, id]);

  const plotPayload = (channel: string) => ({
    experiment_ids: [id],
    codes: selectedCodes,
    decoders: selectedDecoders,
    channel: channel || undefined,
    metrics: [metric],
    zero_mode: zeroMode,
  });

  const showGraph = (channel: string) => {
    if (!schema?.numeric_metrics.includes(metric) || !selectedCodes.length || !selectedDecoders.length) return;
    activePlot.current?.abort();
    const request = new AbortController();
    activePlot.current = request;
    setPlotError("");
    setGraphShown(false);
    setPlotLoading(true);
    api.plot(plotPayload(channel), request.signal).then(data => {
      if (request.signal.aborted) return;
      setSeries(data.series);
      setGraphShown(true);
    }).catch((error: Error) => {
      if (!request.signal.aborted) setPlotError(error.message);
    }).finally(() => {
      if (!request.signal.aborted) setPlotLoading(false);
    });
  };

  const changeChannel = (channel: string) => {
    setSelectedChannel(channel);
    if ((graphShown || plotLoading) && selectedCodes.length && selectedDecoders.length) {
      showGraph(channel);
    } else {
      activePlot.current?.abort();
      setGraphShown(false);
      setPlotLoading(false);
      setPlotError("");
    }
  };

  const progress = useMemo(() => {
    if (!experiment?.progress_total) return 0;
    return Math.round(
      experiment.progress_completed / experiment.progress_total * 100,
    );
  }, [experiment]);

  const plotData = useMemo<Data[]>(() => series.map(item => {
    const labels = [codeLabel(item.code), decoderLabel(item.decoder)];
    if (item.channel) labels.push(channelLabel(item.channel));
    return {
      x: item.x,
      y: item.y,
      type: plotType === "bar" ? "bar" : "scatter",
      mode: plotType === "line" ? "lines+markers" : "markers",
      name: labels.join(" · "),
      hovertemplate: "%{x:.2f} dB<br>%{y:.4g}<extra>%{fullData.name}</extra>",
    };
  }), [series, plotType]);

  const seriesSignature = useMemo(() => series.map(item => (
    `${item.name}:${item.x.length}:${item.y.length}:${item.x[0]}:${item.x.at(-1)}:${item.y[0]}:${item.y.at(-1)}`
  )).join("|"), [series]);

  const plotRevision = useMemo(() => JSON.stringify({
    metric,
    plotType,
    logScale,
    zeroMode,
    seriesSignature,
  }), [logScale, metric, plotType, seriesSignature, zeroMode]);

  const plotLayout = useMemo<Partial<Layout>>(() => ({
    autosize: true,
    height: 540,
    margin: { l: 75, r: 25, t: 35, b: 115 },
    xaxis: { title: { text: "Eb/N0, dB" }, gridcolor: "#e6ebe6" },
    yaxis: {
      title: { text: metricLabel(metric) },
      type: logScale ? "log" : "linear",
      gridcolor: "#e6ebe6",
    },
    legend: { orientation: "h", y: -0.22, x: 0, font: { size: 11 } },
    paper_bgcolor: "#ffffff",
    plot_bgcolor: "#ffffff",
    barmode: "group",
    // Unchanged uirevision preserves ranges selected by the user after Plotly.react.
    uirevision: plotRevision,
  }), [logScale, metric, plotRevision]);

  const handlePlotReady = useCallback((element: HTMLElement) => {
    plotRef.current = { el: element };
  }, []);

  const exportDataset = (format: "csv" | "json") => {
    fetch("/api/plots/export", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ...plotPayload(selectedChannel), format }),
    })
      .then(response => response.blob())
      .then(blob => {
        const link = document.createElement("a");
        link.href = URL.createObjectURL(blob);
        link.download = `plot_dataset.${format}`;
        link.click();
        URL.revokeObjectURL(link.href);
      });
  };

  const exportImage = async (format: "png" | "svg") => {
    if (!plotRef.current) return;
    const Plotly = normalizePlotly(await import("plotly.js-dist-min"));
    await Plotly.downloadImage(plotRef.current.el, {
      format,
      filename: `${experiment?.name || "plot"}_${metric}`,
      width: 1200,
      height: 720,
    });
  };

  if (!experiment) return <div className="loading">Загрузка...</div>;

  const isImported = experiment.source !== "local";
  const processAvailable = !isImported || experiment.log_available;

  return (
    <section>
      <div className="crumb">
        <Link to="/">Эксперименты</Link> / {experiment.name}
      </div>
      <header className="page-header">
        <div>
          <div className="eyebrow">RUN DETAIL</div>
          <h1>{experiment.name}</h1>
          <p>{experiment.description || "Без описания"}</p>
        </div>
        <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
          {isImported && (
            <span className="badge">{SOURCE_LABELS[experiment.source] || experiment.source}</span>
          )}
          <span className={`status ${experiment.status}`}>{experiment.status}</span>
          {experiment.status === "completed" && (
            <button className="button" onClick={() => api.exportExperiment(id, experiment.name)}>
              Export
            </button>
          )}
          <button
            className="button"
            disabled={!experiment.runtime_config_available}
            title={experiment.runtime_config_available ? "" : "Runtime configuration unavailable"}
            onClick={() => api.cloneExperimentPreset(id).then(preset => {
              setActionMessage(`Custom preset «${preset.name}» создан. Эксперимент не запущен.`);
            }).catch((error: Error) => setActionMessage(error.message))}
          >
            Clone as preset
          </button>
        </div>
      </header>

      {actionMessage && <div className="alert">{actionMessage}</div>}

      {!isImported ? (
        <div className="progress-card panel">
          <div className="progress-label">
            <strong>{progress}%</strong>
            <span>
              {experiment.progress_completed} / {experiment.progress_total} серий
            </span>
          </div>
          <div className="progress-track">
            <div style={{ width: `${progress}%` }} />
          </div>
          <div className="current">
            {String(experiment.progress.code || "Ожидание запуска")}
            {experiment.progress.decoder
              ? ` / ${String(experiment.progress.decoder)}`
              : ""}
          </div>
          <div className="compute-strip">
            <div><span>Код</span><strong>{String(experiment.progress.code || "-")}</strong></div>
            <div><span>Декодер</span><strong>{String(experiment.progress.decoder || "-")}</strong></div>
            <div><span>Eb/N0</span><strong>{experiment.progress.ebn0_db !== undefined ? `${String(experiment.progress.ebn0_db)} dB` : "-"}</strong></div>
            <div><span>Этап</span><strong>{String(experiment.progress.stage || experiment.status)}</strong></div>
          </div>
          {!["completed", "failed", "cancelled", "interrupted"].includes(experiment.status) && (
            <button className="button danger" onClick={() => api.cancel(id)}>Отменить вычисление</button>
          )}
        </div>
      ) : (
        <div className="alert" style={{ background: "#eef2ea", color: "#3d5346" }}>
          Импортированный результат: вычисления не выполнялись на этой машине.
          <> Result data: available.</>
          {experiment.runtime_config_available
            ? <> Runtime configuration: available.</>
            : <> Runtime configuration: unavailable.</>}
          {experiment.log_available ? <> Logs: available.</> : <> Logs: unavailable.</>}
        </div>
      )}

      {experiment.error_message && (
        <div className="alert error">{experiment.error_message}</div>
      )}

      <div className="tabs">
        <button
          className={tab === "process" ? "active" : ""}
          onClick={() => setTab("process")}
          disabled={!processAvailable}
        >
          Вычисления и лог
        </button>
        <button
          className={tab === "plots" ? "active" : ""}
          onClick={() => setTab("plots")}
          disabled={experiment.status !== "completed"}
        >
          Графики
        </button>
        <button
          className={tab === "data" ? "active" : ""}
          onClick={() => setTab("data")}
        >
          Данные
        </button>
      </div>

      {tab === "process" && processAvailable && (
        <div className="panel process-panel">
          <div className="panel-heading">
            <div><h2>Ход вычислений</h2><p className="muted">stdout процесса обновляется автоматически</p></div>
            <button className="button" onClick={() => api.logs(id).then(data => setLogs(data.lines))}>Обновить сейчас</button>
          </div>
          <pre ref={logRef} className="debug-console full-console">{logs.join("\n") || "Процесс запускается..."}</pre>
        </div>
      )}

      {tab === "plots" && (
        <div className="plot-stack">
          <div className="panel plot-config-compact">
            <div className={`plot-main-controls${schema?.channels.length ? " with-channel" : ""}`}>
              {!!schema?.channels.length && (
                <label>
                  Канал
                  <select value={selectedChannel} onChange={event => changeChannel(event.target.value)}>
                    {schema.channels.map(channel => (
                      <option key={channel} value={channel}>{channelLabel(channel)}</option>
                    ))}
                    <option value="">Все каналы</option>
                  </select>
                </label>
              )}
              <label>
                Показатель
                <select value={metric} onChange={event => setMetric(event.target.value)}>
                  {(schema?.numeric_metrics || []).map(item => (
                    <option key={item} value={item}>{metricLabel(item)}</option>
                  ))}
                </select>
              </label>
              <label>
                Вид
                <select value={plotType} onChange={event => setPlotType(event.target.value as typeof plotType)}>
                  <option value="line">Линии</option>
                  <option value="scatter">Точки</option>
                  <option value="bar">Столбцы</option>
                </select>
              </label>
              <label>
                Шкала Y
                <select value={logScale ? "log" : "linear"} onChange={event => setLogScale(event.target.value === "log")}>
                  <option value="log">Логарифмическая</option>
                  <option value="linear">Линейная</option>
                </select>
              </label>
              <label>
                Нулевые точки
                <select value={zeroMode} onChange={event => setZeroMode(event.target.value)}>
                  <option value="floor">Показать как 0.5/N</option>
                  <option value="hide">Скрыть</option>
                  <option value="epsilon">Заменить на epsilon</option>
                </select>
              </label>
              <button className="button primary show-plot" disabled={!selectedCodes.length || !selectedDecoders.length || plotLoading} onClick={() => showGraph(selectedChannel)}>
                Показать график
              </button>
            </div>
            <div className="series-filters">
              <div>
                <span className="filter-title">Коды</span>
                <div className="filter-chips">
                  {schema?.codes.map(code => (
                    <button
                      className={`filter-chip ${selectedCodes.includes(code) ? "selected" : ""}`}
                      key={code}
                      onClick={() => setSelectedCodes(current => current.includes(code) ? current.filter(item => item !== code) : [...current, code])}
                    >
                      {codeLabel(code)}
                    </button>
                  ))}
                </div>
              </div>
              <div>
                <span className="filter-title">Декодеры</span>
                <div className="filter-chips">
                  {schema?.decoders.map(decoder => (
                    <button
                      className={`filter-chip ${selectedDecoders.includes(decoder) ? "selected" : ""}`}
                      key={decoder}
                      onClick={() => setSelectedDecoders(current => current.includes(decoder) ? current.filter(item => item !== decoder) : [...current, decoder])}
                    >
                      {decoderLabel(decoder)}
                    </button>
                  ))}
                </div>
              </div>
            </div>
          </div>
          <div className="panel chart-panel">
            <div className="chart-export">
              <div>
                <strong className="chart-heading">{metricLabel(metric)} от Eb/N0</strong>
                <span className="muted">{graphShown ? `${series.length} серий` : plotLoading ? "Загрузка графика…" : "Выберите серии и нажмите «Показать график»"}</span>
              </div>
              {graphShown && <div><button className="button" onClick={() => exportImage("png")}>PNG</button><button className="button" onClick={() => exportImage("svg")}>SVG</button><button className="button" onClick={() => exportDataset("csv")}>CSV</button><button className="button" onClick={() => exportDataset("json")}>JSON</button></div>}
            </div>
            {plotError && (
              <div className="alert error">
                Не удалось построить график: {plotError}
              </div>
            )}
            {graphShown ? (
              <PlotlyChart
                data={plotData}
                layout={plotLayout}
                onReady={handlePlotReady}
              />
            ) : <div className="plot-placeholder">График появится здесь</div>}
          </div>
        </div>
      )}

      {tab === "data" && (
        <div className="panel table-wrap">
          <table>
            <thead>
              <tr>
                {Object.keys(rows[0] || {}).map(key => <th key={key}>{key}</th>)}
              </tr>
            </thead>
            <tbody>
              {rows.map((row, index) => (
                <tr key={index}>
                  {Object.values(row).map((value, cellIndex) => (
                    <td key={cellIndex}>{String(value ?? "")}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
