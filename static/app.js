const categories = [
  ["groceries", "Groceries"], ["transportation", "Transportation / gas"], ["events_concerts", "Events & concerts"],
  ["restaurants", "Restaurants"], ["utilities", "Utilities"], ["rent", "Rent"], ["shopping", "Shopping / retail"],
  ["healthcare", "Healthcare / medical"], ["travel", "Travel"]
];
const goals = [["travel","Travel rewards"],["restaurants","Dining"],["groceries","Groceries"],["rent","Rent rewards"],["events_concerts","Concerts & events"],["shopping","Cash back shopping"],["healthcare","Everyday essentials"]];

function buildSurvey(){
  const spendGrid=document.getElementById('spendGrid');
  const increaseGrid=document.getElementById('increaseGrid');
  const goalGrid=document.getElementById('goalGrid');
  if(!spendGrid) return;
  spendGrid.innerHTML = categories.map(([key,label])=>`<label>${label}<input name="spend_${key}" type="number" min="0" value="0" /></label>`).join('');
  increaseGrid.innerHTML = categories.map(([key,label])=>`<label class="chip"><input type="checkbox" name="increase" value="${key}">${label}</label>`).join('');
  goalGrid.innerHTML = goals.map(([key,label])=>`<label class="chip"><input type="checkbox" name="goals" value="${key}">${label}</label>`).join('');
  document.getElementById('surveyForm').addEventListener('submit', submitSurvey);
}

async function submitSurvey(e){
  e.preventDefault();
  const fd=new FormData(e.target);
  const monthly_spending={};
  categories.forEach(([key])=>{ monthly_spending[key]=Number(fd.get(`spend_${key}`)||0); });
  const payload={
    annual_income:Number(fd.get('annual_income')), credit_score:Number(fd.get('credit_score')),
    utilization:Number(fd.get('utilization')||0), new_cards_24m:Number(fd.get('new_cards_24m')||0),
    missed_payments:fd.get('missed_payments'), annual_fee_ok:fd.get('annual_fee_ok'), max_annual_fee:Number(fd.get('max_annual_fee')||0),
    upcoming_large_purchase:Number(fd.get('upcoming_large_purchase')||0), apply_timing:fd.get('apply_timing'),
    monthly_spending, increase_categories:fd.getAll('increase'), goals:fd.getAll('goals')
  };
  const res=await fetch('/api/recommendations',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});
  const data=await res.json();
  sessionStorage.setItem('perkwise_results', JSON.stringify(data));
  window.location.href='/results';
}

function dollars(n){return Number(n).toLocaleString(undefined,{style:'currency',currency:'USD',maximumFractionDigits:0});}
function offerName(card){return card.current_offer?.name || 'No tracked offer';}
function offerMeta(card){
  const offer=card.current_offer || {};
  const checked=offer.last_checked ? `Checked ${offer.last_checked}` : 'Not checked';
  const confidence=offer.source_confidence || 'Source pending';
  const status=offer.status ? `${offer.status.replace('_',' ')}` : 'tracked';
  return `${status} | ${checked} | ${confidence}`;
}

function renderResults(){
  const table=document.querySelector('#resultsTable tbody');
  if(!table) return;
  const data=JSON.parse(sessionStorage.getItem('perkwise_results') || '{}');
  if(!data.cards){ window.location.href='/survey'; return; }
  const cards=data.cards;
  const eligible=cards.filter(c=>c.modeled_eligible);
  const unlockable=cards.filter(c=>c.current_offer_fit?.can_unlock);
  const checkedDates=cards.map(c=>c.current_offer?.last_checked).filter(Boolean).sort();
  document.getElementById('summary').innerHTML = `
    <div><span>Modeled eligible cards</span><strong>${eligible.length}</strong></div>
    <div><span>Unlockable tracked offers</span><strong>${unlockable.length}</strong></div>
    <div><span>Top first-year value</span><strong>${dollars(Math.max(...cards.map(c=>c.first_year_optimized_value)))}</strong></div>
    <div><span>Your credit band</span><strong>${cards[0]?.credit_band || 'n/a'}</strong></div>
    <div><span>Offer feed checked</span><strong>${checkedDates.at(-1) || 'n/a'}</strong></div>`;
  table.innerHTML=cards.map((c,i)=>`<tr>
    <td>${i+1}</td><td><strong>${c.name}</strong><br><small>${c.issuer}</small></td>
    <td><span class="status ${c.modeled_eligible?'yes':'maybe'}">${c.modeled_eligible?'Modeled eligible':'Review needed'}</span></td>
    <td>${dollars(c.annual_fee)}</td><td>${dollars(c.estimated_annual_value)}</td>
    <td>${dollars(c.first_year_optimized_value)}</td>
    <td><strong>${offerName(c)}</strong><br><small>${offerMeta(c)}</small></td>
    <td>${c.current_offer_fit?.score || 0}/100</td><td>${c.preapproval_score}/100</td></tr>`).join('');
  document.getElementById('details').innerHTML=cards.map(c=>`<article class="detail-card">
    <h3>${c.name}</h3>
    <p>${c.benefits}</p>
    <div class="offer-box">
      <strong>${offerName(c)}</strong>
      <span>${c.current_offer_fit?.reason || 'Offer data pending.'}</span>
      <small>${offerMeta(c)}</small>
      ${c.current_offer?.raw_excerpt ? `<small>Scraped context: ${c.current_offer.raw_excerpt}</small>` : ''}
    </div>
    <p><strong>Why it ranked here:</strong> ${c.modeled_eligible?'It passed the prototype eligibility screen.':(c.eligibility_reasons.join(' ')||'It needs additional review.')} Ongoing estimated value: ${dollars(c.estimated_annual_value)}. First-year optimized value: ${dollars(c.first_year_optimized_value)}.</p>
    <a class="source" href="${c.source}" target="_blank" rel="noreferrer">Verify issuer terms</a>
  </article>`).join('');
}

async function renderAdminOffers(){
  const table=document.querySelector('#reviewTable tbody');
  if(!table) return;
  const res=await fetch('/api/offers');
  const data=await res.json();
  const run=data.latest_run || {};
  const queue=data.review_queue || [];
  document.getElementById('adminSummary').innerHTML = `
    <div><span>Latest run</span><strong>${run.generated_at ? run.generated_at.slice(0,10) : 'n/a'}</strong></div>
    <div><span>Offers checked</span><strong>${run.offer_count || 0}</strong></div>
    <div><span>Needs review</span><strong>${run.low_confidence_count || queue.length}</strong></div>
    <div><span>Failed</span><strong>${run.failed_count || 0}</strong></div>
    <div><span>Source</span><strong>${run.source || 'n/a'}</strong></div>`;
  table.innerHTML = queue.length ? queue.map(item=>`<tr>
    <td><strong>${item.card_name}</strong><br><small>${item.issuer}</small></td>
    <td>${item.status || 'needs review'}</td>
    <td>${item.confidence || 'low'}</td>
    <td>${dollars(item.estimated_value || 0)}</td>
    <td>${dollars(item.minimum_spend || 0)}</td>
    <td>${(item.created_at || '').slice(0,10)}</td>
    <td><small>${item.error || item.raw_excerpt || 'No context captured.'}</small></td>
  </tr>`).join('') : `<tr><td colspan="7">No low-confidence scrapes in the current queue.</td></tr>`;
}

buildSurvey();
renderResults();
renderAdminOffers();
