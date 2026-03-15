/* ── Dashboard JS ── */

/* Today's date in topbar */
document.getElementById('todayDate').textContent =
  new Date().toLocaleDateString('en-IN', { weekday:'long', year:'numeric', month:'long', day:'numeric' });

/* ── Chart defaults ── */
Chart.defaults.color = '#94a3b8';
Chart.defaults.font.family = "'DM Sans', sans-serif";
Chart.defaults.font.size = 12;

/* ── Trend Line Chart ── */
const trendCtx = document.getElementById('trendChart').getContext('2d');

const trendGradient = trendCtx.createLinearGradient(0, 0, 0, 220);
trendGradient.addColorStop(0,   'rgba(16,185,129,0.25)');
trendGradient.addColorStop(1,   'rgba(16,185,129,0)');

new Chart(trendCtx, {
  type: 'line',
  data: {
    labels: trendLabels,
    datasets: [{
      label: 'Expenses (₹)',
      data: trendData,
      borderColor: '#10b981',
      backgroundColor: trendGradient,
      borderWidth: 2.5,
      pointBackgroundColor: '#10b981',
      pointBorderColor: '#050d1a',
      pointBorderWidth: 2,
      pointRadius: 4,
      pointHoverRadius: 6,
      fill: true,
      tension: 0.4,
    }]
  },
  options: {
    responsive: true,
    maintainAspectRatio: false,
    interaction: { mode: 'index', intersect: false },
    plugins: {
      legend: { display: false },
      tooltip: {
        backgroundColor: 'rgba(10,22,40,0.95)',
        borderColor: 'rgba(52,211,153,0.3)',
        borderWidth: 1,
        padding: 12,
        callbacks: {
          label: ctx => ` ₹${ctx.parsed.y.toFixed(2)}`
        }
      }
    },
    scales: {
      x: {
        grid: { color: 'rgba(52,211,153,0.05)' },
        ticks: { maxTicksLimit: 10 }
      },
      y: {
        grid: { color: 'rgba(52,211,153,0.05)' },
        beginAtZero: true,
        suggestedMax: Math.max(...trendData) < 100 ? 500 : undefined,
        ticks: {
          stepSize: Math.max(...trendData) < 100 ? 100 : undefined,
          callback: v => '₹' + v.toLocaleString('en-IN')
        }
      }
    }
  }
});

/* ── Category Donut Chart ── */
const catCtx = document.getElementById('categoryChart').getContext('2d');

new Chart(catCtx, {
  type: 'doughnut',
  data: {
    labels: catLabels,
    datasets: [{
      data: catData,
      backgroundColor: catColors,
      borderColor: '#0a1628',
      borderWidth: 3,
      hoverOffset: 8,
    }]
  },
  options: {
    responsive: true,
    maintainAspectRatio: false,
    cutout: '70%',
    plugins: {
      legend: { display: false },
      tooltip: {
        backgroundColor: 'rgba(10,22,40,0.95)',
        borderColor: 'rgba(52,211,153,0.3)',
        borderWidth: 1,
        padding: 12,
        callbacks: {
          label: ctx => ` ₹${ctx.parsed.toFixed(2)} (${((ctx.parsed / ctx.dataset.data.reduce((a,b)=>a+b,0))*100).toFixed(1)}%)`
        }
      }
    }
  }
});

/* Build custom legend */
const legendEl = document.getElementById('categoryLegend');
const total = catData.reduce((a, b) => a + b, 0);
catLabels.forEach((label, i) => {
  const pct = total > 0 ? ((catData[i] / total) * 100).toFixed(1) : 0;
  legendEl.innerHTML += `
    <div class="legend-item">
      <div class="legend-dot" style="background:${catColors[i]}"></div>
      <span class="legend-label">${label}</span>
      <span class="legend-val">₹${catData[i].toFixed(0)}</span>
    </div>`;
});

/* ── Sidebar toggle (mobile) ── */
function toggleSidebar() {
  document.getElementById('sidebar').classList.toggle('open');
}

/* ── Export dropdown ── */
function toggleExport() {
  document.getElementById('exportDropdown').classList.toggle('open');
}

document.addEventListener('click', e => {
  const wrap = document.querySelector('.export-wrap');
  if (wrap && !wrap.contains(e.target)) {
    document.getElementById('exportDropdown').classList.remove('open');
  }
});

/* ── Month/year filter ── */
function applyFilter() {
  const month = document.getElementById('monthFilter').value;
  const year  = document.getElementById('yearFilter').value;
  window.location.href = `/dashboard?month=${month}&year=${year}`;
}

/* ── Search table ── */
function filterTable(query) {
  const q = query.toLowerCase().trim();
  document.querySelectorAll('.tx-row').forEach(row => {
    const text = row.dataset.search || '';
    row.classList.toggle('hidden', q && !text.includes(q));
  });
}

/* ── Modals ── */
function openModal(id) {
  document.getElementById(id).classList.add('open');
  document.body.style.overflow = 'hidden';
}

function closeModal(id) {
  document.getElementById(id).classList.remove('open');
  document.body.style.overflow = '';
}

function closeOnOverlay(e, id) {
  if (e.target === e.currentTarget) closeModal(id);
}

/* Set today's date as default in add form */
const dateInput = document.getElementById('expenseDate');
if (dateInput) {
  dateInput.value = new Date().toISOString().split('T')[0];
}

/* ── Edit expense ── */
function editExpense(id, desc, amount, category, date, notes) {
  document.getElementById('editExpenseId').value = id;
  document.getElementById('editDesc').value      = desc;
  document.getElementById('editAmount').value    = amount;
  document.getElementById('editCategory').value  = category;
  document.getElementById('editDate').value      = date;
  document.getElementById('editNotes').value     = notes;
  openModal('editExpenseModal');
}

/* ── Delete expense ── */
function deleteExpense(id) {
  document.getElementById('deleteExpenseId').value = id;
  openModal('deleteModal');
}

/* ── Keyboard close ── */
document.addEventListener('keydown', e => {
  if (e.key === 'Escape') {
    ['addExpenseModal','editExpenseModal','deleteModal'].forEach(closeModal);
  }
});

/* ── Animate progress bars on load ── */
document.querySelectorAll('.progress-fill').forEach(bar => {
  const target = bar.style.width;
  bar.style.width = '0%';
  requestAnimationFrame(() => {
    setTimeout(() => { bar.style.width = target; }, 100);
  });
});

// ── Improved sidebar toggle with overlay ──
function toggleSidebar() {
  const sidebar = document.getElementById('sidebar');
  const overlay = document.getElementById('sidebarOverlay');
  sidebar.classList.toggle('open');
  if (overlay) overlay.classList.toggle('open');
  document.body.style.overflow = sidebar.classList.contains('open') ? 'hidden' : '';
}

function closeSidebar() {
  const sidebar = document.getElementById('sidebar');
  const overlay = document.getElementById('sidebarOverlay');
  sidebar.classList.remove('open');
  if (overlay) overlay.classList.remove('open');
  document.body.style.overflow = '';
}

// Close sidebar on nav item click (mobile)
document.addEventListener('DOMContentLoaded', function() {
  if (window.innerWidth <= 900) {
    document.querySelectorAll('.nav-item').forEach(function(item) {
      item.addEventListener('click', closeSidebar);
    });
  }

  // Close sidebar on resize to desktop
  window.addEventListener('resize', function() {
    if (window.innerWidth > 900) {
      closeSidebar();
      document.body.style.overflow = '';
    }
  });
});
