import { Component, onMounted, onPatched, onWillStart, onWillUnmount, useRef } from "@odoo/owl";
import { loadBundle } from "@web/core/assets";

/**
 * A line graph in a My Day section, drawn with Odoo's own Chart.js.
 * props.chart: { labels: [...], datasets: [{ label, data, color }], summary }.
 * The summary (one sentence) is the canvas's text for screen readers.
 */
export class MyDayChart extends Component {
    static template = "my_day.Chart";
    static props = { chart: Object };

    setup() {
        this.canvas = useRef("canvas");
        onWillStart(() => loadBundle("web.chartjs_lib"));
        onMounted(() => this.draw());
        onPatched(() => this.draw());
        onWillUnmount(() => this.chart?.destroy());
    }

    draw() {
        this.chart?.destroy();
        const { labels, datasets } = this.props.chart;
        const ink = getComputedStyle(this.canvas.el).color;
        this.chart = new window.Chart(this.canvas.el, {
            type: "line",
            data: {
                labels,
                datasets: datasets.map((d) => ({
                    label: d.label,
                    data: d.data,
                    borderColor: d.color,
                    backgroundColor: d.color,
                    borderWidth: 2,
                    tension: 0.3,
                    pointRadius: 3,
                    pointHoverRadius: 5,
                })),
            },
            options: {
                maintainAspectRatio: false,
                animation: false,
                interaction: { mode: "index", intersect: false },
                plugins: {
                    legend: { position: "bottom", labels: { color: ink, usePointStyle: true, boxWidth: 8 } },
                },
                scales: {
                    x: { ticks: { color: ink }, grid: { display: false } },
                    y: { beginAtZero: true, ticks: { color: ink, precision: 0 } },
                },
            },
        });
    }
}
