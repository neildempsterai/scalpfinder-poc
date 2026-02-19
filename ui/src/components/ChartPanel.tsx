import { useEffect, useMemo, useRef } from 'react'
import {
  createChart,
  CrosshairMode,
  IChartApi,
  ISeriesApi,
  UTCTimestamp,
} from 'lightweight-charts'

import type { Bar, Indicators } from '../lib/types'

export type ChartType = 'CANDLE' | 'LINE'

export default function ChartPanel(props: {
  bars: Bar[]
  indicators: Indicators
  chartType: ChartType
  showVolume: boolean
  showEma: boolean
  showVwap: boolean
  volumeHeight?: number // 0.05–0.4, fraction of chart for volume pane (default 0.12)
}) {
  const { bars, indicators, chartType, showVolume, showEma, showVwap, volumeHeight = 0.12 } = props

  const containerRef = useRef<HTMLDivElement | null>(null)
  const chartRef = useRef<IChartApi | null>(null)

  const candleRef = useRef<ISeriesApi<'Candlestick'> | null>(null)
  const lineRef = useRef<ISeriesApi<'Line'> | null>(null)
  const volRef = useRef<ISeriesApi<'Histogram'> | null>(null)
  const ema9Ref = useRef<ISeriesApi<'Line'> | null>(null)
  const ema21Ref = useRef<ISeriesApi<'Line'> | null>(null)
  const vwapRef = useRef<ISeriesApi<'Line'> | null>(null)

  const candleData = useMemo(() => {
    return bars.map((b) => ({
      time: b.time as UTCTimestamp,
      open: b.open,
      high: b.high,
      low: b.low,
      close: b.close,
    }))
  }, [bars])

  const lineData = useMemo(() => {
    return bars.map((b) => ({
      time: b.time as UTCTimestamp,
      value: b.close,
    }))
  }, [bars])

  const volumeData = useMemo(() => {
    return bars.map((b) => ({
      time: b.time as UTCTimestamp,
      value: b.volume,
      color: b.close >= b.open ? 'rgba(34,197,94,0.55)' : 'rgba(239,68,68,0.55)',
    }))
  }, [bars])

  const ema9Data = useMemo(() => {
    return indicators.ema9.map((p) => ({ time: p.time as UTCTimestamp, value: p.value }))
  }, [indicators.ema9])

  const ema21Data = useMemo(() => {
    return indicators.ema21.map((p) => ({ time: p.time as UTCTimestamp, value: p.value }))
  }, [indicators.ema21])

  const vwapData = useMemo(() => {
    return indicators.vwap.map((p) => ({ time: p.time as UTCTimestamp, value: p.value }))
  }, [indicators.vwap])

  useEffect(() => {
    const el = containerRef.current
    if (!el) return

    const rect = el.getBoundingClientRect()

    const chart = createChart(el, {
      width: Math.max(10, Math.floor(rect.width)),
      height: Math.max(10, Math.floor(rect.height)),
      layout: {
        background: { color: '#0b1017' },
        textColor: 'rgba(230,237,243,0.9)',
      },
      grid: {
        vertLines: { color: 'rgba(255,255,255,0.06)' },
        horzLines: { color: 'rgba(255,255,255,0.06)' },
      },
      crosshair: {
        mode: CrosshairMode.Magnet,
      },
      rightPriceScale: {
        borderColor: 'rgba(255,255,255,0.10)',
      },
      timeScale: {
        borderColor: 'rgba(255,255,255,0.10)',
        timeVisible: true,
        secondsVisible: true,
      },
    })

    const candle = chart.addCandlestickSeries({
      upColor: '#22c55e',
      downColor: '#ef4444',
      wickUpColor: '#22c55e',
      wickDownColor: '#ef4444',
      borderVisible: false,
    })

    const line = chart.addLineSeries({
      color: '#60a5fa',
      lineWidth: 2,
    })

    const volume = chart.addHistogramSeries({
      priceScaleId: '',
      priceFormat: { type: 'volume' },
      scaleMargins: { top: 0.88, bottom: 0 },
    })

    const ema9 = chart.addLineSeries({ color: '#f59e0b', lineWidth: 1 })
    const ema21 = chart.addLineSeries({ color: 'rgba(245,158,11,0.55)', lineWidth: 1 })
    const vwap = chart.addLineSeries({ color: 'rgba(96,165,250,0.7)', lineWidth: 1 })

    chartRef.current = chart
    candleRef.current = candle
    lineRef.current = line
    volRef.current = volume
    ema9Ref.current = ema9
    ema21Ref.current = ema21
    vwapRef.current = vwap

    const ro = new ResizeObserver(() => {
      const w = Math.max(10, Math.floor(el.clientWidth))
      const h = Math.max(10, Math.floor(el.clientHeight))
      chart.applyOptions({ width: w, height: h })
    })
    ro.observe(el)

    return () => {
      ro.disconnect()
      chart.remove()
      chartRef.current = null
      candleRef.current = null
      lineRef.current = null
      volRef.current = null
      ema9Ref.current = null
      ema21Ref.current = null
      vwapRef.current = null
    }
  }, [])

  useEffect(() => {
    const candle = candleRef.current
    const line = lineRef.current
    const volume = volRef.current
    const ema9 = ema9Ref.current
    const ema21 = ema21Ref.current
    const vwap = vwapRef.current

    if (!candle || !line || !volume || !ema9 || !ema21 || !vwap) return

    if (chartType === 'CANDLE') {
      candle.setData(candleData)
      line.setData([])
    } else {
      candle.setData([])
      line.setData(lineData)
    }

    if (showVolume) {
      volume.setData(volumeData)
      const volTop = Math.max(0.6, Math.min(0.98, 1 - volumeHeight))
      volume.applyOptions({ scaleMargins: { top: volTop, bottom: 0 } })
    } else {
      volume.setData([])
    }

    if (showEma) {
      ema9.setData(ema9Data)
      ema21.setData(ema21Data)
    } else {
      ema9.setData([])
      ema21.setData([])
    }

    if (showVwap) {
      vwap.setData(vwapData)
    } else {
      vwap.setData([])
    }

    chartRef.current?.timeScale().fitContent()
  }, [
    candleData,
    lineData,
    volumeData,
    ema9Data,
    ema21Data,
    vwapData,
    chartType,
    showVolume,
    showEma,
    showVwap,
    volumeHeight,
  ])

  return <div ref={containerRef} style={{ width: '100%', height: '100%' }} />
}
