const paths = {
  list: '<path d="m3 6 1.6 1.6L8 4m-5 8 1.6 1.6L8 10m-5 8 1.6 1.6L8 16M12 6h9m-9 6h9m-9 6h9"/>',
  heart: '<path d="M20.5 5.7a5.4 5.4 0 0 0-8.5.8 5.4 5.4 0 0 0-8.5-.8C-1 11 6 16 12 21c6-5 13-10 8.5-15.3Z"/>',
  store: '<path d="M4 13v8h16v-8M4 3h16l2 7a2.5 2.5 0 0 1-5 0 2.5 2.5 0 0 1-5 0 2.5 2.5 0 0 1-5 0 2.5 2.5 0 0 1-5 0ZM7 10l1-7m9 7-1-7m-4 7V3m-3 18v-6h6v6"/>',
  help: '<circle cx="12" cy="12" r="9.5"/><path d="M9.4 9a2.65 2.65 0 1 1 4.2 2.2Q12 12 12 13.5m0 3h.01"/>',
  send: '<path d="m21.5 2.5-7 19-3.4-8.6-8.6-3.4Zm0 0L11.1 12.9"/>',
  more: '<path d="M5 12h.01M12 12h.01M19 12h.01" stroke-width="3.5"/>',
  check: '<path d="m4 12 5 5L20 6"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  minus: '<path d="M5 12h14"/>',
  x: '<path d="m6 6 12 12M6 18 18 6"/>',
  edit: '<path d="M4 15 16 3a3.55 3.55 0 0 1 5 5L9 20l-6 1Zm10-10 5 5"/>',
  trash: '<path d="M3 6h18M9 6V3h6v3m-10 0 1 15h12l1-15M10 10v7m4-7v7"/>',
  down: '<path d="m6 9 6 6 6-6"/>',
  cart: '<path d="M2 3h3l3 13h11l3-10H6"/><circle cx="9" cy="20" r="1"/><circle cx="18" cy="20" r="1"/>',
  external: '<path d="M10 5H4v15h15v-6M14 3h7v7m0-7L10 14"/>',
  leaf: '<path fill="currentColor" stroke="none" d="M20 2C14 7 2 2 4 15c1 1 6-5 11-5-4 2-11 7-12 11h2l3-4C21 21 22 9 20 2"/>',
  bag: '<path d="M5 7h14l2 14H3Zm4 2V6a3 3 0 0 1 6 0v3M9 13q3 5 6 0"/>',
}
function icon(name, size = 20) {
  return `<svg aria-hidden="true" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" stroke-width="1.9">${paths[name]}</svg>`
}
const $ = s => document.querySelector(s)
const main = $('#main')
const dialog = $('dialog')
const escape = str => String(str ?? '').replace(/[&<>"']/g, c =>
  ({'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'}[c]))
const sample = (name, shop, items, art) => ({
  name, shop, art, items: items.map(name => ({name, quantity: 1}))
})
const lists = JSON.parse(localStorage.getItem('cartly.lists') ?? 'null') ?? [
  sample('Weekly groceries', 'fresh', ['Bananas', 'Milk', 'Eggs', 'Avocados', 'Sourdough bread'], 'groceries'),
  sample('Pasta night', 'basket', ['Spaghetti', 'Cherry tomatoes', 'Parmesan cheese', 'Olive oil', 'Garlic'], 'pasta'),
]
lists.forEach(l => { if (!l.id) l.id = crypto.randomUUID() })
const save = () => localStorage.setItem('cartly.lists', JSON.stringify(lists))
const jobs = new Map()
const sending = new Set()
const shops = []
const shopFor = id => shops.find(s => s.id === id)
const listFor = id => lists.find(l => l.id === id)
const cartId = location.pathname.split('/cart/')[1]
let prefShop = 'fresh'
let menu = ''
let toastTimer

function toast(message) {
  if (dialog.open) {
    let error = dialog.querySelector('.danger')
    if (!error) {
      error = document.createElement('p')
      error.className = 'danger'
      error.setAttribute('role','alert')
      dialog.querySelector('.modal-head').after(error)
    }
    error.textContent = message
    dialog.scrollTop = 0
    return
  }
  const el = $('#toast')
  el.textContent = message
  el.hidden = false
  clearTimeout(toastTimer)
  toastTimer = setTimeout(() => el.hidden = true, 4000)
}
async function api(path, body) {
  const res = await fetch('/api/' + path, body ? {
    method: 'POST', headers: {'Content-Type':'application/json'}, body: JSON.stringify(body)
  } : {})
  const data = await res.json().catch(() => ({}))
  if (!res.ok) throw new Error(data.error || 'Could not load this request. Please try again.')
  return data
}
async function refresh() {
  const data = await api('state')
  shops.splice(0, shops.length, ...data.shops)
}
function modal(title, html) {
  dialog.innerHTML = `<div class="modal-head"><h2 id="modal-title">${escape(title)}</h2>
    ${tool('close','x','Close')}</div>${html}`
  dialog.showModal()
  dialog.querySelector('input')?.focus()
  dialog.scrollTop = 0
}
function tool(action, glyph, label, disabled = false) {
  return `<button type="button" data-do="${action}" class="tool" title="${escape(label)}"
    aria-label="${escape(label)}" ${disabled ? 'disabled' : ''}>${icon(glyph,18)}</button>`
}
function mark(s) {
  const glyph = {fresh:'leaf', basket:'bag'}[s.id] || 'store'
  return `<span class="mark ${glyph}">${icon(glyph,18)}</span>`
}
function shopLabel(s) {
  return `${mark(s)}<span class="truncate">${escape(s.name)}</span>${s.kind === 'Demo' ? '<small>Demo</small>' : ''}`
}
function dropdown(id, current) {
  const open = menu === id
  return `<div class="dropdown">
    <button class="select" data-do="dropdown" data-menu="${id}" aria-expanded="${open}">
      ${shopLabel(shopFor(current))}${icon('down',18)}</button>
    ${open ? `<div class="menu">${shops.map(s =>
      `<button data-do="switch" data-shop="${s.id}">${shopLabel(s)}${current === s.id ? icon('check',18):''}</button>`
    ).join('')}<button class="green" data-do="addShop">${icon('plus')}Add shop</button></div>` : ''}
  </div>`
}
const filenames = {
  bananas:'banana', avocados:'avocado', 'sourdough bread':'bread', 'cherry tomatoes':'tomatoes',
  'parmesan cheese':'parmesan', 'olive oil':'olive-oil', 'orange juice':'orange-juice',
  apples:'apple', chicken:'chicken-meat', pasta:'spaghetti', onions:'red-onions', lemons:'lemon',
}
const known = 'avocado banana bread tomato tomatoes parmesan eggs milk whole-milk spaghetti garlic salmon fish-steak flour sugar oats bacon rice butter beef-steak broccoli carrots lettuce cucumber cheese spinach yogurt blueberries strawberries strawberry mozzarella kiwi potatoes coffee chocolate water almond-milk greek-yogurt'.split(' ')
function photo(src, name) {
  return `<span class="photo">${src ? `<img src="${escape(src)}" alt="${escape(name)}">` : icon('bag',22)}</span>`
}
document.addEventListener('error', e => {
  if (e.target.matches?.('.photo img')) e.target.parentElement.innerHTML = icon('bag',22)
}, true)
function row(item, i, shop) {
  const name = item.name.toLowerCase()
  const preferred = shop.preferences[name]
  const file = filenames[name] || (known.includes(name) && name)
  return `<div class="row" data-item="${i}">
    ${photo(preferred?.image || (file && `/static/images/${file}.webp`), item.name)}
    <button class="item-name" data-do="editItem" title="Edit item">${escape(item.name)}</button>
    ${preferred ? `<span class="favorite" title="${escape(preferred.name)}">${icon('heart',16)}</span>` : ''}
    <div class="qty">${tool('minus','minus',`Decrease ${item.name}`, item.quantity === 1)}
    <span>${item.quantity}</span>${tool('plus','plus',`Increase ${item.name}`,item.quantity === 99)}</div>
    ${tool('remove','x',`Remove ${item.name}`)}
  </div>`
}
function listCard(l) {
  const s = shopFor(l.shop)
  const count = l.items.length
  const open = menu === 'more' + l.id
  const job = jobs.get(l.job)
  const locked = sending.has(l.id) || (l.job && !job)
  return `<article data-list="${l.id}">
    <div class="card-head">
      <span class="art ${l.art}"><img src="/static/${l.art}.svg" alt=""></span>
      <h2><button data-do="rename" title="Rename list">${escape(l.name)}</button></h2>
      <span class="count">${count} item${count === 1 ? '' : 's'}</span>
      <div class="dropdown more">
        <button data-do="dropdown" data-menu="more${l.id}" class="tool" aria-label="List options" aria-expanded="${open}">${icon('more',22)}</button>
        ${open ? `<div class="menu">
          <button data-do="send" ${count && !l.job && !locked ? '' : 'disabled'}>${icon('send',17)}Send this list</button>
          <button data-do="rename">${icon('edit',17)}Rename list</button>
          <button data-do="delete" class="danger">${icon('trash',17)}Delete list</button></div>` : ''}
      </div>
    </div>
    ${job ? result(job) : locked ? '<p class="notice">Looking for products...</p>' : `
      ${dropdown(l.id, l.shop)}
      <div class="items">${l.items.map((item,i) => row(item,i,s)).join('')}</div>
      <button class="add" data-do="add">${icon('plus',19)}Add item</button>`}
  </article>`
}
function result(job, cart = false) {
  const s = shopFor(job.shop)
  const selected = job.lines.filter(l => l.product)
  const missing = job.lines.filter(l => l.skipped)
  const back = '<button class="back" data-do="back">Edit list</button>'
  let html = `<div class="shop-line">${shopLabel(s)}</div>`
  if (job.status === 'searching') return html + `<p class="notice"><span class="spinner"></span>${escape(job.progress || 'Finding products...')}</p>` + back
  if (['interrupted','failed'].includes(job.status)) {
    return html + `<p class="notice">${escape(job.error || 'Search interrupted. Please send this list again.')}</p>
      <div class="actions">${back}<button class="primary" data-do="retry">Try again</button></div>`
  }
  if (job.status === 'waiting') {
    const pending = job.lines.filter(l => l.options)
    return html + `<p class="notice">Your agent needs your input on ${pending.length} item${pending.length !== 1 ? 's' : ''}.</p>
      <div class="actions">${back}<button class="primary" data-do="choose">Review matches</button></div>`
  }
  if (missing.length) html += `<p class="notice">Skipped: ${escape(missing.map(l => l.name).join(', '))}</p>`
  html += selected.map(l => `<div class="row">${productInfo(l.product,true)}<strong>&times; ${l.quantity}</strong></div>`).join('')
  if (job.cart && job.profile.browser) {
    const list = job.profile.kind === 'REMA 1000'
    const active = job.window && job.window.state !== 'failed'
    const message = job.window?.message || `Open a separate window on this computer to fill ${list ?
      'your REMA 1000 shopping list for Køb & Hent' : 'your BilkaToGo cart'}. Review prices, location and quantities there.`
    return html + `<p class="notice">${job.window?.state === 'filling' ? '<span class="spinner"></span>' : ''}${escape(message)}</p>
      <div class="actions">${cart ? '' : back}${active ? '' :
        `<button class="primary" data-do="window" data-job="${job.id}">${icon('cart',18)}Fill ${list ? 'list' : 'cart'} & review ${icon('external',16)}</button>`}</div>`
  }
  if (cart) {
    const total = selected.reduce((sum,l) => sum + l.product.cents*l.quantity,0)
    return html + `<div class="total">Subtotal <b>$${(total/100).toFixed(2)}</b></div>
      <p class="notice">This is a demo cart. No order will be placed or payment taken.</p>`
  }
  if (job.cart && s.kind !== 'Demo') html += `<p class="notice">Opening this link ${s.kind === 'WooCommerce' ?
    'replaces your existing shop cart and opens checkout' : 'loads these items in the shop'}. Verify quantities and prices before paying.</p>`
  return html + `<div class="actions">${back}${job.cart ?
    `<a href="${escape(job.cart)}" target="_blank" rel="noopener" class="primary">${icon('cart',18)}Review cart ${icon('external',16)}</a>` : ''}</div>`
}
function productInfo(p, link = false) {
  const title = link && p.url ? `<a href="${escape(p.url)}" target="_blank" rel="noopener">${escape(p.name)} ${icon('external',13)}</a>` : escape(p.name)
  return `${photo(p.image,p.name)}<span class="details"><b>${title}</b>
    <span>${escape(p.description)}</span></span><strong>${escape(p.price)}</strong>`
}
function page() {
  return ['#preferred','#shops'].includes(location.hash) ? location.hash.slice(1) : 'lists'
}
function render() {
  if (cartId) return
  const current = page()
  document.querySelectorAll('nav a').forEach(a => {
    if (a.hash === '#' + current) a.setAttribute('aria-current','page')
    else a.removeAttribute('aria-current')
  })
  const title = {lists:'Shopping lists', preferred:'Preferred items', shops:'Shops'}[current]
  document.title = `${title} | Cartly`
  if (current === 'lists') {
    const available = lists.filter(l => l.items.length && !l.job && !sending.has(l.id))
    main.innerHTML = `<section class="hero">
        <div><h1>Shopping lists</h1>
        <p>Build your lists and let your shopping agent fill the carts.</p>
        <div class="actions">
          <button class="primary" data-do="sendAll" ${available.length ? '' : 'disabled'}>${icon('send',19)}Send ${available.length > 1 ? 'all ' : ''}to agent</button>
          <button class="secondary" data-do="new">${icon('plus')}New list</button>
        </div></div>
        <img class="hero-art" src="/static/cart.svg" alt="">
      </section>
      <div class="grid">${lists.map(listCard).join('') || '<p class="notice">Create a new list to start shopping.</p>'}</div>`
    return
  }
  if (current === 'shops') {
    main.innerHTML = `<section class="sub"><h1>Shops</h1>
      <button class="primary" data-do="addShop">${icon('plus')}Add shop</button></section>
      <article>${shops.map(s => `<div class="row">${mark(s)}
        <div class="details"><b>${escape(s.name)}</b><span>${escape(s.url || 'Local sample catalog')}</span></div>
        <small>${s.kind || 'Detect on first use'}</small>
        <button class="green" data-do="viewPreferred" data-shop="${s.id}">${icon('heart',17)}${Object.keys(s.preferences).length} preferred</button>
        </div>`).join('')}</article>`
    return
  }
  main.innerHTML = `<section class="sub"><h1>Preferred items</h1>${dropdown('pref',prefShop)}</section>
    <article><p>When you choose between matches, your agent remembers your pick for this shop.</p>
    ${Object.entries(shopFor(prefShop).preferences).map(([q,p]) =>
      `<div class="row pref" data-query="${escape(q)}"><b>${escape(q)}</b>${productInfo(p)}
      <button class="green" data-do="change">Change</button>${tool('forget','trash','Forget preference')}</div>`
    ).join('') || '<p class="notice">No preferred items for this shop yet.</p>'}</article>`
}

function listForm(l) {
  modal(l ? 'Rename list' : 'New list', `<form id="list" data-id="${l?.id || ''}">
    <label>List name<input name="title" required maxlength="90" placeholder="Weekend breakfast" value="${escape(l?.name)}"></label>
    ${!l ? `<label>Shop<select name="shop">${shops.map(s =>
      `<option value="${s.id}">${escape(s.name)}${s.kind === 'Demo' ? ' (Demo)' : ''}</option>`).join('')}</select></label>
      <label>Items (optional)<textarea name="items" rows="5" placeholder="One per line, e.g.&#10;2x Bananas&#10;Milk"></textarea></label>` : ''}
    <button class="primary">${l ? 'Save changes':'Create list'}</button></form>`)
}
function shopForm(l) {
  modal('Add shop', `<form id="shop" data-id="${l?.id || ''}">
    <p>BilkaToGo and REMA 1000 are already in the shop menu. To add a Shopify or WooCommerce 10+ store, enter its final homepage URL.</p>
    <label>Shop name<input name="title" maxlength="45" required placeholder="My local grocer"></label>
    <label>Website<input name="url" maxlength="250" type="url" required placeholder="https://example.com"></label>
    <button class="primary">Add shop</button></form>`)
}
function itemForm(l, i) {
  const item = l.items[i]
  modal(item ? 'Edit item' : 'Add items', `<form id="items" data-id="${l.id}" data-index="${i}">
    ${item ? `<label>Item name<input required name="items" maxlength="90" value="${escape(item.name)}"></label>` :
    `<label>One item per line<textarea name="items" rows="5" required placeholder="Apples&#10;2x Milk&#10;Bread"></textarea></label>
     ${shopFor(l.shop).kind === 'Demo' ? '<p>Try milk, cheese, coffee, tomatoes or yogurt to compare products in this demo shop.</p>':
       ['BilkaToGo','REMA 1000'].includes(shopFor(l.shop).kind) ? '<p>Use Danish names for best results, e.g. mælk, æg or kaffe.</p>' : ''}`}
    <button class="primary">${item ? 'Save changes':'Add to list'}</button></form>`)
  dialog.querySelector('textarea')?.focus()
}
function parseItems(raw, items = []) {
  const result = structuredClone(items)
  for (const line of raw.split('\n').map(x => x.trim()).filter(Boolean)) {
    const [,qty,name] = line.match(/^(?:(\d+)\s*x\s+)?(.+)$/i)
    const prior = result.find(i => i.name.toLowerCase() === name.toLowerCase())
    const quantity = (prior?.quantity || 0) + Number(qty ?? 1)
    if (name.length > 90 || quantity > 99 || Number(qty) === 0) throw Error('Use up to 90 characters and 1-99 units per item.')
    if (prior) prior.quantity = quantity
    else result.push({name, quantity})
  }
  if (result.length > 60) throw Error('Each list can contain up to 60 items.')
  return result
}
function choices(options, label, current = '') {
  return `<p>${escape(label)}</p><div class="choices">${options.map(p =>
    `<button data-do="pick" data-sku="${escape(p.id)}" class="option ${p.id === current ? 'chosen' : ''}">
      ${productInfo(p)}${p.id === current ? icon('check',16):''}</button>`).join('')}</div>`
}
function pick(l) {
  const job = jobs.get(l.job)
  const line = job.lines.find(x => x.options)
  const title = line.options.length ? `Choose ${line.name}` : `No matches for ${line.name}`
  modal(title, `<div data-choice="${l.id}" data-query="${escape(line.name)}">
    <div class="shop-line">${shopLabel(shopFor(l.shop))} &middot; ${escape(l.name)}</div>
    ${line.unavailable ? `<p>${escape(line.unavailable)} is unavailable.</p>` : ''}
    ${choices(line.options, line.options.length ?
      'Pick a product to add to your cart. We’ll remember your choice for this shop.' :
      'Skip this item or edit your list and try a different search.')}
    <div class="actions"><button class="back" data-do="back">Edit list</button>
    <button class="secondary" data-do="skip">Skip item</button></div></div>`)
}
function nextChoice() {
  if (dialog.open || page() !== 'lists') return
  const l = lists.find(l => jobs.get(l.job)?.status === 'waiting' && !jobs.get(l.job).resolving)
  if (!l) return
  // Another list from the same shop may have asked while this one was queued.
  const job = jobs.get(l.job)
  const line = job.lines.find(line => line.options)
  const saved = shopFor(l.shop).preferences[line.name.toLowerCase()]
  if (!saved || !line.options.some(p => p.id === saved.id)) return pick(l)
  job.resolving = true
  api(`jobs/${job.id}/choose`, {name:line.name, sku:saved.id})
    .then(() => poll(l, job.id))
    .catch(e => { job.resolving = false; toast(e.message) })
}
async function poll(l, id = l.job) {
  if (!id || l.job !== id || !lists.includes(l)) return
  try {
    const job = await api('jobs/' + id)
    if (id !== l.job || !lists.includes(l)) return
    const previous = jobs.get(id)
    jobs.set(id,job)
    if (job.status === 'searching') {
      if (previous?.progress !== job.progress) render()
      setTimeout(() => poll(l,id), 1000)
      return
    }
    await refresh()
    render()
    if (job.window) watchWindow(job)
    nextChoice()
  } catch (e) {
    jobs.set(id,{status:'failed',lines:[],error:e.message,shop:l.shop})
    render()
  }
}
function watchWindow(job) {
  if (!job.window || job.window.state === 'failed') return
  setTimeout(async () => {
    if (jobs.get(job.id) !== job) return
    try {
      const current = await api('jobs/' + job.id)
      if (current.window?.message !== job.window.message) {
        job.window = current.window
        if (cartId) renderCart(job)
        else render()
      }
      watchWindow(job)
    } catch (e) { toast(e.message) }
  }, job.window.state === 'filling' ? 1000 : 5000)
}
async function send(l) {
  if (l.job || sending.has(l.id) || !l.items.length) return
  sending.add(l.id)
  render()
  try {
    const job = await api('jobs', l)
    l.job = job.id
    save()
    await poll(l)
  } catch (e) { toast(e.message) }
  finally { sending.delete(l.id); render() }
}
async function click(btn) {
  const action = btn.dataset.do
  const block = btn.closest('[data-choice]')
  const l = listFor(block?.dataset.choice || btn.closest('[data-list]')?.dataset.list)
  const i = Number(btn.closest('[data-item]')?.dataset.item)
  const query = btn.closest('[data-query]')?.dataset.query
  const oldMenu = menu
  menu = ''
  if (oldMenu) render()
  switch (action) {
    case 'close': dialog.close(); return
    case 'dropdown': menu = oldMenu === btn.dataset.menu ? '' : btn.dataset.menu; break
    case 'switch':
      if (l) l.shop = btn.dataset.shop
      else prefShop = btn.dataset.shop
      break
    case 'new': return listForm()
    case 'rename': return listForm(l)
    case 'addShop': return shopForm(l)
    case 'add': case 'editItem': return itemForm(l,i)
    case 'plus': l.items[i].quantity++; break
    case 'minus': l.items[i].quantity--; break
    case 'remove': l.items.splice(i,1); break
    case 'delete':
      return modal('Delete list?', `<p>Remove ${escape(l.name)} from your shopping lists? Your preferences will stay saved.</p>
        <button class="primary" data-do="confirmDelete" data-list="${l.id}">Delete list</button>`)
    case 'confirmDelete': lists.splice(lists.indexOf(l),1); dialog.close(); break
    case 'send': return send(l)
    case 'retry': jobs.delete(l.job); delete l.job; return send(l)
    case 'window': {
      const job = jobs.get(btn.dataset.job)
      btn.disabled = true
      try {
        job.window = await api(`jobs/${job.id}/window`, {})
        watchWindow(job)
        if (cartId) return renderCart(job)
      } finally { btn.disabled = false }
      break
    }
    case 'sendAll': return Promise.all(lists.map(send))
    case 'choose': return pick(l)
    case 'back': jobs.delete(l.job); delete l.job; dialog.close(); break
    case 'pick': case 'skip':
      if (block) {
        await api(`jobs/${l.job}/choose`, {name:query, sku:btn.dataset.sku, skip:action === 'skip'})
        dialog.close()
        return poll(l)
      }
      await api(`shops/${prefShop}/preferences`, {query, sku:btn.dataset.sku})
      dialog.close()
      await refresh()
      break
    case 'viewPreferred': prefShop = btn.dataset.shop; location.hash = 'preferred'; return
    case 'change': {
      const preferences = await api(`shops/${prefShop}/preferences`)
      const pref = preferences.find(p => p.query === query)
      return modal(`Change ${query}`, `<div data-query="${escape(query)}">
        ${choices(pref.options,'Choose a preferred product for your next order.',pref.product.id)}</div>`)
    }
    case 'forget':
      await api(`shops/${prefShop}/preferences`, {query, remove:true})
      await refresh()
      toast('Your agent will ask again next time.')
      break
    case 'help':
      return modal('How it works', `<ol>
        <li><b>Write a list.</b> Add one item per line. Use 2x for two units, or adjust quantities with the buttons.</li>
        <li><b>Choose your shop.</b> Try the local demo shops or add a compatible online store.</li>
        <li><b>Send to your agent.</b> Send all unsent lists, or use a list’s menu to send it on its own. Each list gets a separate cart.</li>
        <li><b>Pick your products.</b> Choose between matches. Manage saved choices by shop in Preferred items.</li>
        <li><b>Review your cart.</b> Open the link to load your products. You review and pay at the shop. Your agent never pays.</li>
      </ol><p>Lists stay in this browser. Shops, agent requests and preferences stay on this computer.</p>`)
  }
  save()
  render()
}
document.addEventListener('click', event => {
  const btn = event.target.closest('[data-do]')
  if (btn) click(btn).catch(e => toast(e.message))
  else if (menu) { menu = ''; render() }
})
document.addEventListener('keydown', event => {
  if (event.key === 'Escape' && menu) { menu = ''; render() }
})
dialog.addEventListener('submit', async event => {
  event.preventDefault()
  const form = event.target
  const data = Object.fromEntries(new FormData(form))
  const l = listFor(form.dataset.id)
  event.submitter.disabled = true
  try {
    if (data.title !== undefined && !data.title.trim()) throw Error('Enter a name.')
    if (form.id === 'list') {
      if (l) l.name = data.title.trim()
      else lists.unshift({id:crypto.randomUUID(), name:data.title.trim(), shop:data.shop,
                         art:'groceries', items:parseItems(data.items)})
    } else if (form.id === 'shop') {
      const shop = await api('shops', {name:data.title, url:data.url})
      await refresh()
      if (l) l.shop = shop.id
      else prefShop = shop.id
      toast('Shop added')
    } else {
      if (!data.items.trim()) throw Error('Enter at least one item.')
      const item = l.items[Number(form.dataset.index)]
      if (item) item.name = data.items.trim()
      else l.items = parseItems(data.items, l.items)
    }
    save()
    dialog.close()
    render()
  } catch (e) {
    event.submitter.disabled = false
    toast(e.message)
  }
})
window.addEventListener('hashchange', () => {
  dialog.close()
  menu = ''
  render()
  nextChoice()
})
function renderCart(job) {
  main.innerHTML = `<section class="sub"><h1>${escape(job.name)}</h1><a href="/" class="secondary">Back to lists</a></section>
    <article>${result(job,true)}</article>`
}
async function init() {
  document.querySelectorAll('[data-icon]').forEach(el => el.innerHTML = icon(el.dataset.icon))
  await refresh()
  if (cartId) {
    document.querySelectorAll('nav a').forEach(a => a.href = '/' + a.hash)
    const job = await api('jobs/' + cartId)
    if (job.status !== 'ready' || !(job.profile.kind === 'Demo' || job.profile.browser)) throw Error('Cart unavailable.')
    jobs.set(job.id, job)
    renderCart(job)
    watchWindow(job)
    return
  }
  for (const l of lists) {
    if (!shopFor(l.shop)) { l.shop = 'fresh'; delete l.job }
    if (l.job) poll(l)
  }
  render()
}
init().catch(e => main.textContent = e.message)
