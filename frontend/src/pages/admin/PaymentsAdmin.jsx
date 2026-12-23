import React, { useEffect, useState } from 'react';
import axios from 'axios';
import { Plus, X, IndianRupee, Search, CheckCircle, XCircle, Edit3, Trash2, RotateCcw, Eye, Filter, CreditCard, QrCode, Building2 } from 'lucide-react';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const STATUS_STYLES = {
  paid: { bg: '#d1fae5', color: '#065f46', label: 'Paid' },
  pending: { bg: '#fef3c7', color: '#92400e', label: 'Pending' },
  verification_pending: { bg: '#dbeafe', color: '#1e40af', label: 'Verification Pending' },
  rejected: { bg: '#fee2e2', color: '#991b1b', label: 'Rejected' },
  refunded: { bg: '#f3e8ff', color: '#6b21a8', label: 'Refunded' },
};

const METHOD_ICONS = {
  razorpay: CreditCard, upi: QrCode, bank_transfer: Building2, manual: IndianRupee,
};

const METHOD_LABELS = {
  razorpay: 'Razorpay', upi: 'UPI', bank_transfer: 'Bank Transfer', manual: 'Manual',
};

export default function PaymentsAdmin() {
  const [membershipPlans, setMembershipPlans] = useState([]);
  useEffect(() => {
    axios.get(`${API}/admin/membership-plans`).then(r => setMembershipPlans(r.data || [])).catch(() => {});
  }, []);
  const planOptions = (current = '') => {
    const options = membershipPlans.map(p => ({ value: p.key, label: p.label || p.key }));
    if (current && current !== 'all' && !options.some(p => p.value === current)) options.push({ value: current, label: current });
    return options;
  };

  const [payments, setPayments] = useState([]);
  const [loading, setLoading] = useState(true);
  const [showAddModal, setShowAddModal] = useState(false);
  const [editModal, setEditModal] = useState(null);
  const [detailModal, setDetailModal] = useState(null);
  const [refundModal, setRefundModal] = useState(null);
  const [toast, setToast] = useState('');
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');
  const [methodFilter, setMethodFilter] = useState('all');
  const [form, setForm] = useState({ member_name: '', member_email: '', membership_type: 'academic', amount: '', payment_method: 'manual', purpose: 'membership', notes: '', member_id: '', utr_number: '' });
  const [editForm, setEditForm] = useState({});
  const [refundNotes, setRefundNotes] = useState('');
  const [payerSearch, setPayerSearch] = useState('');
  const [payerResults, setPayerResults] = useState([]);
  const [payerSearching, setPayerSearching] = useState(false);
  const [payerSelected, setPayerSelected] = useState(false);
  const [page, setPage] = useState(1);
  const PER_PAGE = 20;
  const token = localStorage.getItem('idsea_token');
  const headers = { Authorization: `Bearer ${token}` };

  const showToast = (msg) => { setToast(msg); setTimeout(() => setToast(''), 3000); };

  const load = async () => {
    try {
      const r = await axios.get(`${API}/admin/payments`, { headers });
      // Sort by newest first
      const sorted = (r.data || []).sort((a, b) => new Date(b.created_at || 0) - new Date(a.created_at || 0));
      setPayments(sorted);
      setPage(1);
    } catch (e) { console.error(e); }
    setLoading(false);
  };

  useEffect(() => { load(); }, []);

  const handleAdd = async () => {
    if (!form.member_name || !form.amount) { showToast('Name and amount are required'); return; }
    try {
      await axios.post(`${API}/admin/payments/manual`, { ...form, amount: parseFloat(form.amount) }, { headers });
      showToast('Payment recorded'); setShowAddModal(false); load();
      setForm({ member_name: '', member_email: '', membership_type: 'academic', amount: '', payment_method: 'manual', purpose: 'membership', notes: '', member_id: '', utr_number: '' });
      setPayerSelected(false); setPayerSearch(''); setPayerResults([]);
    } catch (e) { showToast(e.response?.data?.detail || 'Error recording payment'); }
  };

  const searchPayers = async (q) => {
    setPayerSearch(q);
    if (q.length < 2) { setPayerResults([]); return; }
    setPayerSearching(true);
    try {
      const r = await axios.get(`${API}/admin/members`, { params: { search: q }, headers });
      setPayerResults(r.data.slice(0, 10));
    } catch { setPayerResults([]); }
    setPayerSearching(false);
  };

  const selectPayer = (m) => {
    setForm(f => ({
      ...f,
      member_name: `${m.prefix || ''} ${m.name}`.trim(),
      member_email: m.email || '',
      membership_type: m.membership_type || 'academic',
      member_id: m.membership_id || m.id || '',
    }));
    setPayerSearch(''); setPayerResults([]); setPayerSelected(true);
  };

  const handleVerify = async (paymentId, action) => {
    try {
      await axios.put(`${API}/admin/payments/${paymentId}/verify-utr`, { action }, { headers });
      showToast(action === 'approve' ? 'Payment approved!' : 'Payment rejected');
      load();
    } catch { showToast('Action failed'); }
  };

  const handleEdit = async () => {
    if (!editModal) return;
    try {
      await axios.put(`${API}/admin/payments/${editModal.id}`, editForm, { headers });
      showToast('Payment updated'); setEditModal(null); load();
    } catch { showToast('Update failed'); }
  };

  const handleDelete = async (paymentId) => {
    if (!window.confirm('Delete this payment? This will reset linked registration/membership status.')) return;
    try {
      await axios.delete(`${API}/admin/payments/${paymentId}`, { headers });
      showToast('Payment deleted'); load();
    } catch { showToast('Delete failed'); }
  };

  const gatewayReceipt = Boolean(refundModal?.razorpay_order_id);
  const [refundBusy,setRefundBusy]=useState(false);
  const gatewayRefund = async mode => {
    if(refundBusy || !refundModal)return;
    const id=refundModal.razorpay_payment_id;
    if(mode==='gateway' && window.prompt('Return '+money(refundModal)+' to the original payment method for '+refundModal.member_name+'? Type '+id+' to confirm.')!==id)return;
    setRefundBusy(true);
    try{
      const {data}=await axios.post(API+'/admin/payments/'+refundModal.id+'/refund',{
        mode, reference:refundNotes.trim(), confirm:id, currency:refundModal.currency || 'INR',
        amount_minor:Math.round(refundModal.amount*100)
      },{headers});
      showToast(data.message+' · '+data.reference);setRefundModal(null);load();
    }catch(err){showToast(err.response?.data?.detail || 'Check gateway status');load();setRefundModal(null);}
    finally{setRefundBusy(false);}
  };
  const handleRefund = async () => {
    if (!refundModal) return;
    if(!refundNotes.trim()) {showToast('Enter the external refund reference');return;}
    if(!window.confirm('Confirm the money has already been returned outside IDSEA?'))return;
    try {
      await axios.post(`${API}/admin/payments/${refundModal.id}/refund`, { notes: refundNotes, external_confirmation:true }, { headers });
      showToast('External refund recorded'); setRefundModal(null); setRefundNotes(''); load();
    } catch { showToast('Refund failed'); }
  };

  const filtered = payments.filter(p => {
    if (statusFilter !== 'all' && p.status !== statusFilter) return false;
    if (methodFilter !== 'all' && p.payment_method !== methodFilter) return false;
    if (search) {
      const s = search.toLowerCase();
      return (p.member_name || '').toLowerCase().includes(s) || (p.member_email || '').toLowerCase().includes(s) ||
        (p.utr_number || '').toLowerCase().includes(s) || (p.razorpay_payment_id || '').toLowerCase().includes(s) || (p.id || '').toLowerCase().includes(s);
    }
    return true;
  });

  const money = p => (p.currency==='USD'?'$':'₹')+Number(p.amount || 0).toLocaleString();
  const totals = status => ['INR','USD'].map(currency=>money({currency,amount:payments.filter(p=>p.status===status && (p.currency||'INR')===currency).reduce((n,p)=>n+Number(p.amount||0),0)})).join(' / ');
  const totalRevenue=totals('paid');
  const pendingVerification = payments.filter(p => p.status === 'verification_pending').length;
  const refundedTotal=totals('refunded');

  const StatusBadge = ({ status }) => {
    const s = STATUS_STYLES[status] || STATUS_STYLES.pending;
    return <span style={{ background: s.bg, color: s.color, padding: '3px 10px', borderRadius: '10px', fontSize: '11px', fontWeight: 700, whiteSpace: 'nowrap' }}>{s.label}</span>;
  };

  const MethodBadge = ({ method }) => {
    const Icon = METHOD_ICONS[method] || IndianRupee;
    return (
      <span style={{ display: 'inline-flex', alignItems: 'center', gap: '4px', fontSize: '12px', color: '#374151', fontWeight: 600 }}>
        <Icon size={13} /> {METHOD_LABELS[method] || method}
      </span>
    );
  };

  return (
    <div>
      {toast && <div className="toast-success">{toast}</div>}
      <div className="page-header">
        <h1 className="page-title" data-testid="payments-title">Payment Management</h1>
        <button onClick={() => setShowAddModal(true)} className="btn-primary" data-testid="add-payment-btn"><Plus size={16} /> Record Payment</button>
      </div>

      {/* Stats */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(160px, 1fr))', gap: '14px', marginBottom: '20px' }}>
        {[
          { label: 'Total Revenue', value: totalRevenue, color: '#1e7a4d', bg: '#d1fae5' },
          { label: 'Total Payments', value: payments.length, color: '#0c3c60', bg: '#dbeafe' },
          { label: 'Awaiting Verification', value: pendingVerification, color: '#1e40af', bg: '#dbeafe' },
          { label: 'Paid', value: payments.filter(p => p.status === 'paid').length, color: '#1e7a4d', bg: '#d1fae5' },
          { label: 'Refunded', value: refundedTotal, color: '#6b21a8', bg: '#f3e8ff' },
        ].map(({ label, value, color, bg }) => (
          <div key={label} className="stat-card">
            <div style={{ width: '36px', height: '36px', borderRadius: '8px', background: bg, display: 'flex', alignItems: 'center', justifyContent: 'center', marginBottom: '10px' }}>
              <IndianRupee size={16} style={{ color }} />
            </div>
            <div style={{ fontSize: '1.4rem', fontWeight: 800, color, fontFamily: 'Poppins', lineHeight: 1 }}>{value}</div>
            <div style={{ fontSize: '11px', color: '#6b7280', marginTop: '4px' }}>{label}</div>
          </div>
        ))}
      </div>

      {/* Filters */}
      <div style={{ display: 'flex', gap: '12px', marginBottom: '16px', flexWrap: 'wrap', alignItems: 'center' }}>
        <div style={{ position: 'relative', flex: '1 1 240px' }}>
          <Search size={15} style={{ position: 'absolute', left: '10px', top: '50%', transform: 'translateY(-50%)', color: '#9ca3af' }} />
          <input value={search} onChange={e => setSearch(e.target.value)} placeholder="Search name, email, UTR, ID..." className="form-input"
            style={{ paddingLeft: '34px', height: '38px', fontSize: '13px' }} data-testid="payment-search" />
        </div>
        <select value={statusFilter} onChange={e => setStatusFilter(e.target.value)} className="form-select" style={{ width: 'auto', height: '38px', fontSize: '13px' }} data-testid="status-filter">
          <option value="all">All Status</option>
          <option value="paid">Paid</option>
          <option value="pending">Pending</option>
          <option value="verification_pending">Verification Pending</option>
          <option value="rejected">Rejected</option>
          <option value="refunded">Refunded</option>
        </select>
        <select value={methodFilter} onChange={e => setMethodFilter(e.target.value)} className="form-select" style={{ width: 'auto', height: '38px', fontSize: '13px' }} data-testid="method-filter">
          <option value="all">All Methods</option>
          <option value="razorpay">Razorpay</option>
          <option value="upi">UPI</option>
          <option value="bank_transfer">Bank Transfer</option>
          <option value="manual">Manual</option>
        </select>
      </div>

      {/* Table */}
      <div style={{ overflowX: 'auto' }}>
        <table className="admin-table" data-testid="payments-table">
          <thead>
            <tr>
              <th>Payer</th>
              <th>Purpose</th>
              <th>Amount</th>
              <th>Method</th>
              <th>Transaction ID</th>
              <th>Status</th>
              <th>Date</th>
              <th style={{ textAlign: 'center' }}>Actions</th>
            </tr>
          </thead>
          <tbody>
            {loading ? <tr><td colSpan={8} style={{ textAlign: 'center', padding: '40px', color: '#9ca3af' }}>Loading...</td></tr>
              : filtered.length === 0 ? <tr><td colSpan={8} style={{ textAlign: 'center', padding: '40px', color: '#9ca3af' }}>No payments found</td></tr>
                : filtered.slice((page - 1) * PER_PAGE, page * PER_PAGE).map(p => (
                  <tr key={p.id} data-testid={`payment-row-${p.id}`}>
                    <td>
                      <div style={{ fontWeight: 600, fontSize: '13px', color: '#111827' }}>{p.member_name || 'N/A'}</div>
                      <div style={{ fontSize: '11px', color: '#9ca3af' }}>{p.member_email}</div>
                    </td>
                    <td>
                      <span style={{ fontSize: '12px', color: '#6b7280', textTransform: 'capitalize' }}>{(p.purpose || 'membership').replace('_', ' ')}</span>
                      {p.membership_type && <div style={{ fontSize: '11px', color: '#9ca3af' }}>{p.membership_type}</div>}
                    </td>
                    <td style={{ fontWeight: 700, color: p.status === 'refunded' ? '#6b21a8' : '#1e7a4d', fontFamily: 'Poppins', whiteSpace: 'nowrap' }}>
                      {p.status === 'refunded' ? <s>{money(p)}</s> : money(p)}
                    </td>
                    <td><MethodBadge method={p.payment_method} /></td>
                    <td style={{ fontSize: '12px', maxWidth: '200px' }}>
                      {p.payment_method === 'razorpay' ? (
                        <div>
                          {p.razorpay_payment_id && <div style={{ color: '#1e40af', fontWeight: 600 }} title={p.razorpay_payment_id}>{p.razorpay_payment_id.substring(0, 18)}...</div>}
                          {p.razorpay_order_id && <div style={{ color: '#9ca3af', fontSize: '10px' }}>Order: {p.razorpay_order_id.substring(0, 18)}</div>}
                        </div>
                      ) : p.utr_number ? (
                        <span style={{ color: '#0c3c60', fontWeight: 600 }}>{p.utr_number}</span>
                      ) : <span style={{ color: '#d1d5db' }}>-</span>}
                    </td>
                    <td><StatusBadge status={p.status} /></td>
                    <td style={{ fontSize: '12px', color: '#9ca3af', whiteSpace: 'nowrap' }}>{p.created_at ? new Date(p.created_at).toLocaleDateString('en-IN', { day: '2-digit', month: 'short', year: 'numeric' }) : '-'}</td>
                    <td>
                      <div style={{ display: 'flex', gap: '4px', justifyContent: 'center', flexWrap: 'wrap' }}>
                        {/* View */}
                        <button onClick={() => setDetailModal(p)} title="View Details" data-testid={`view-${p.id}`}
                          style={{ background: '#f0f9ff', color: '#0c3c60', border: 'none', padding: '5px 8px', borderRadius: '4px', cursor: 'pointer', fontSize: '11px', fontWeight: 600 }}>
                          <Eye size={13} />
                        </button>
                        {/* Approve/Deny for verification_pending */}
                        {p.status === 'verification_pending' && (
                          <>
                            <button onClick={() => handleVerify(p.id, 'approve')} title="Approve" data-testid={`approve-${p.id}`}
                              style={{ background: '#d1fae5', color: '#065f46', border: 'none', padding: '5px 8px', borderRadius: '4px', cursor: 'pointer', fontSize: '11px', fontWeight: 700 }}>
                              <CheckCircle size={13} />
                            </button>
                            <button onClick={() => handleVerify(p.id, 'reject')} title="Reject" data-testid={`reject-${p.id}`}
                              style={{ background: '#fee2e2', color: '#991b1b', border: 'none', padding: '5px 8px', borderRadius: '4px', cursor: 'pointer', fontSize: '11px', fontWeight: 700 }}>
                              <XCircle size={13} />
                            </button>
                          </>
                        )}
                        {/* Edit */}
                        {p.status !== 'refunded' && (
                          <button onClick={() => { setEditModal(p); setEditForm({ utr_number: p.utr_number || '', notes: p.notes || '', member_name: p.member_name || '', member_email: p.member_email || '', amount: p.amount || 0 }); }}
                            title="Edit" data-testid={`edit-${p.id}`}
                            style={{ background: '#fef3c7', color: '#92400e', border: 'none', padding: '5px 8px', borderRadius: '4px', cursor: 'pointer', fontSize: '11px' }}>
                            <Edit3 size={13} />
                          </button>
                        )}
                        {/* Refund (only for paid) */}
                        {p.status === 'paid' && (
                          <button onClick={() => { setRefundModal(p); setRefundNotes(''); }} title={p.razorpay_order_id?"Manage Razorpay refund":"Record external refund"} data-testid={`refund-${p.id}`}
                            style={{ background: '#f3e8ff', color: '#6b21a8', border: 'none', padding: '5px 8px', borderRadius: '4px', cursor: 'pointer', fontSize: '11px', fontWeight: 700 }}>
                            <RotateCcw size={13} />
                          </button>
                        )}
                        {/* Delete */}
                        <button onClick={() => handleDelete(p.id)} title="Delete" data-testid={`delete-${p.id}`}
                          style={{ background: '#fee2e2', color: '#991b1b', border: 'none', padding: '5px 8px', borderRadius: '4px', cursor: 'pointer', fontSize: '11px' }}>
                          <Trash2 size={13} />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
          </tbody>
        </table>
        {/* Pagination */}
        {filtered.length > PER_PAGE && (
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '14px 16px', borderTop: '1px solid #e5e7eb', background: '#f8fafc' }}>
            <span style={{ fontSize: '12px', color: '#6b7280' }}>Showing {(page - 1) * PER_PAGE + 1}-{Math.min(page * PER_PAGE, filtered.length)} of {filtered.length}</span>
            <div style={{ display: 'flex', gap: '6px' }}>
              <button onClick={() => setPage(p => Math.max(1, p - 1))} disabled={page === 1} style={{ padding: '6px 14px', borderRadius: '6px', border: '1px solid #e5e7eb', background: 'white', cursor: page === 1 ? 'default' : 'pointer', opacity: page === 1 ? 0.4 : 1, fontSize: '12px', fontWeight: 600 }}>Prev</button>
              <span style={{ padding: '6px 12px', fontSize: '12px', fontWeight: 700, color: '#0c3c60' }}>Page {page} of {Math.ceil(filtered.length / PER_PAGE)}</span>
              <button onClick={() => setPage(p => Math.min(Math.ceil(filtered.length / PER_PAGE), p + 1))} disabled={page >= Math.ceil(filtered.length / PER_PAGE)} style={{ padding: '6px 14px', borderRadius: '6px', border: '1px solid #e5e7eb', background: 'white', cursor: page >= Math.ceil(filtered.length / PER_PAGE) ? 'default' : 'pointer', opacity: page >= Math.ceil(filtered.length / PER_PAGE) ? 0.4 : 1, fontSize: '12px', fontWeight: 600 }}>Next</button>
            </div>
          </div>
        )}
      </div>

      {/* Detail Modal */}
      {detailModal && (
        <div className="modal-overlay">
          <div className="modal-content" style={{ maxWidth: '540px' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '20px' }}>
              <h2 style={{ fontFamily: 'Poppins', fontSize: '17px', fontWeight: 700, color: '#0c3c60', margin: 0 }}>Payment Details</h2>
              <button onClick={() => setDetailModal(null)} style={{ background: 'none', border: 'none', cursor: 'pointer', color: '#9ca3af' }}><X size={20} /></button>
            </div>
            <div style={{ display: 'grid', gap: '10px', fontSize: '14px' }}>
              {[
                ['Payment ID', detailModal.id],
                ['Payer', detailModal.member_name],
                ['Email', detailModal.member_email],
                ['Purpose', (detailModal.purpose || 'membership').replace('_', ' ')],
                ['Membership Type', detailModal.membership_type],
                ['Amount', money(detailModal)],
                ['Method', METHOD_LABELS[detailModal.payment_method] || detailModal.payment_method],
                ['Status', detailModal.status],
                ...(detailModal.razorpay_order_id ? [['Razorpay Order ID', detailModal.razorpay_order_id]] : []),
                ...(detailModal.razorpay_payment_id ? [['Razorpay Payment ID', detailModal.razorpay_payment_id]] : []),
                ...(detailModal.utr_number ? [['UTR / Reference', detailModal.utr_number]] : []),
                ...(detailModal.event_registration_id ? [['Event Registration ID', detailModal.event_registration_id]] : []),
                ...(detailModal.member_id ? [['Member ID', detailModal.member_id]] : []),
                ...(detailModal.refund_status ? [['Refund Status', detailModal.refund_status]] : []),
                ...(detailModal.refund_date ? [['Refund Date', new Date(detailModal.refund_date).toLocaleDateString('en-IN')]] : []),
                ...(detailModal.notes ? [['Notes', detailModal.notes]] : []),
                ['Created', detailModal.created_at ? new Date(detailModal.created_at).toLocaleString('en-IN') : '-'],
              ].map(([label, val]) => val ? (
                <div key={label} style={{ display: 'flex', justifyContent: 'space-between', padding: '8px 12px', background: '#f8fafc', borderRadius: '6px' }}>
                  <span style={{ color: '#6b7280', fontSize: '13px' }}>{label}</span>
                  <strong style={{ color: '#111827', fontSize: '13px', textAlign: 'right', maxWidth: '60%', wordBreak: 'break-all' }}>{val}</strong>
                </div>
              ) : null)}
            </div>
            <div style={{ display: 'flex', justifyContent: 'flex-end', marginTop: '16px' }}>
              <button onClick={() => setDetailModal(null)} className="btn-secondary">Close</button>
            </div>
          </div>
        </div>
      )}

      {/* Edit Modal */}
      {editModal && (
        <div className="modal-overlay">
          <div className="modal-content" style={{ maxWidth: '440px' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '20px' }}>
              <h2 style={{ fontFamily: 'Poppins', fontSize: '17px', fontWeight: 700, color: '#0c3c60', margin: 0 }}>Edit Payment</h2>
              <button onClick={() => setEditModal(null)} style={{ background: 'none', border: 'none', cursor: 'pointer', color: '#9ca3af' }}><X size={20} /></button>
            </div>
            <div className="form-group"><label className="form-label">Payer Name</label><input value={editForm.member_name} onChange={e => setEditForm(f => ({ ...f, member_name: e.target.value }))} className="form-input" /></div>
            <div className="form-group"><label className="form-label">Email</label><input value={editForm.member_email} onChange={e => setEditForm(f => ({ ...f, member_email: e.target.value }))} className="form-input" /></div>
            <div className="form-group"><label className="form-label">Amount ({editForm.currency || "original currency"})</label><input type="number" value={editForm.amount} onChange={e => setEditForm(f => ({ ...f, amount: e.target.value }))} className="form-input" /></div>
            <div className="form-group"><label className="form-label">UTR / Transaction Reference</label><input value={editForm.utr_number} onChange={e => setEditForm(f => ({ ...f, utr_number: e.target.value }))} className="form-input" placeholder="Enter correct UTR" data-testid="edit-utr" /></div>
            <div className="form-group"><label className="form-label">Notes</label><textarea value={editForm.notes} onChange={e => setEditForm(f => ({ ...f, notes: e.target.value }))} className="form-textarea" rows={2} placeholder="Admin notes..." /></div>
            <div style={{ display: 'flex', gap: '10px', justifyContent: 'flex-end', marginTop: '16px' }}>
              <button onClick={() => setEditModal(null)} className="btn-secondary">Cancel</button>
              <button onClick={handleEdit} className="btn-primary" data-testid="save-edit-btn">Save Changes</button>
            </div>
          </div>
        </div>
      )}

      {/* Refund Modal */}
      {refundModal && (
        <div className="modal-overlay">
          <div className="modal-content" style={{ maxWidth: '440px' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '20px' }}>
              <h2 style={{ fontFamily: 'Poppins', fontSize: '17px', fontWeight: 700, color: '#6b21a8', margin: 0 }}>Refund Payment</h2>
              <button onClick={() => setRefundModal(null)} style={{ background: 'none', border: 'none', cursor: 'pointer', color: '#9ca3af' }}><X size={20} /></button>
            </div>
            <div style={{ background: '#f3e8ff', padding: '16px', borderRadius: '10px', marginBottom: '16px' }}>
              <div style={{ fontSize: '14px', color: '#374151' }}><strong>{refundModal.member_name}</strong></div>
              <div style={{ fontSize: '13px', color: '#6b7280' }}>Amount: <strong style={{ color: '#6b21a8' }}>{money(refundModal)}</strong></div>
              <div style={{ fontSize: '12px', color: '#6b7280', marginTop: '4px' }}>Method: {METHOD_LABELS[refundModal.payment_method] || refundModal.payment_method}</div>
            </div>
            {gatewayReceipt ? <>
              <p>Razorpay · {refundModal.razorpay_payment_id} · {refundModal.refund_status || 'No refund recorded'}</p>
              <p>Super Admin only. Issuing a full refund returns money to the original payment method.</p>
              {!['submitting','pending','review'].includes(refundModal.refund_status) &&
                <button className="btn-primary" disabled={refundBusy} onClick={()=>gatewayRefund('gateway')}>Issue full refund {money(refundModal)}</button>}
              <label style={{display:'block',margin:'16px 0'}}>Existing refund ID<input className="form-input" value={refundModal.gateway_refund_id || refundNotes} onChange={e=>setRefundNotes(e.target.value)}/></label>
              <button className="btn-secondary" disabled={refundBusy} onClick={()=>gatewayRefund('check')}>Check refund status</button>
            </> : <>
            <div className="form-group"><label className="form-label">External refund reference</label><textarea value={refundNotes} onChange={e => setRefundNotes(e.target.value)} className="form-textarea" rows={2} placeholder="Reason for refund..." data-testid="refund-notes" /></div>
            <p style={{ fontSize: '12px', color: '#991b1b', marginBottom: '12px' }}>No money will be transferred. This will record an external refund and update linked event/membership registration status.</p>
            <div style={{ display: 'flex', gap: '10px', justifyContent: 'flex-end' }}>
              <button onClick={() => setRefundModal(null)} className="btn-secondary">Cancel</button>
              <button onClick={handleRefund} className="btn-primary" data-testid="confirm-refund-btn" style={{ background: '#6b21a8' }}>Record external refund</button>
            </div></>}
          </div>
        </div>
      )}

      {/* Add Manual Payment Modal */}
      {showAddModal && (
        <div className="modal-overlay">
          <div className="modal-content" style={{ maxWidth: '520px', maxHeight: '85vh', overflowY: 'auto' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '20px' }}>
              <h2 style={{ fontFamily: 'Poppins', fontSize: '17px', fontWeight: 700, color: '#0c3c60', margin: 0 }}>Record Payment</h2>
              <button onClick={() => { setShowAddModal(false); setPayerSelected(false); setPayerSearch(''); setPayerResults([]); }} style={{ background: 'none', border: 'none', cursor: 'pointer', color: '#9ca3af' }}><X size={20} /></button>
            </div>

            {/* Member Search */}
            <div style={{ background: '#f8fafc', borderRadius: '10px', padding: '14px', marginBottom: '16px', border: '1px solid #e5e7eb' }}>
              <div style={{ fontFamily: 'Poppins', fontWeight: 600, fontSize: '13px', color: '#0c3c60', marginBottom: '10px' }}>Select Payee (Search Members)</div>
              {payerSelected ? (
                <div style={{ background: '#d1fae5', borderRadius: '8px', padding: '10px 12px', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }} data-testid="selected-payer-badge">
                  <div>
                    <span style={{ fontWeight: 600, fontSize: '13px', color: '#065f46' }}>{form.member_name}</span>
                    {form.member_id && <span style={{ marginLeft: '8px', fontSize: '11px', color: '#6b7280', fontFamily: 'monospace' }}>{form.member_id}</span>}
                    <div style={{ fontSize: '11px', color: '#6b7280' }}>{form.member_email} | {form.membership_type}</div>
                  </div>
                  <button onClick={() => {
                    setPayerSelected(false); setPayerSearch('');
                    setForm(f => ({ ...f, member_name: '', member_email: '', member_id: '', membership_type: 'academic' }));
                  }} style={{ background: 'none', border: 'none', cursor: 'pointer', color: '#991b1b' }}><X size={14} /></button>
                </div>
              ) : (
                <div style={{ position: 'relative' }}>
                  <Search size={15} style={{ position: 'absolute', left: '10px', top: '50%', transform: 'translateY(-50%)', color: '#9ca3af' }} />
                  <input value={payerSearch} onChange={e => searchPayers(e.target.value)} placeholder="Search by name, email, or membership ID..."
                    className="form-input" style={{ paddingLeft: '34px', fontSize: '13px' }} data-testid="payer-search-input" />
                  {payerSearching && <div style={{ fontSize: '12px', color: '#9ca3af', padding: '6px 0' }}>Searching...</div>}
                  {payerResults.length > 0 && (
                    <div style={{ border: '1px solid #e5e7eb', borderRadius: '8px', marginTop: '6px', maxHeight: '200px', overflowY: 'auto', background: 'white', boxShadow: '0 4px 12px rgba(0,0,0,0.1)' }} data-testid="payer-results-list">
                      {payerResults.map(m => (
                        <div key={m.id} onClick={() => selectPayer(m)} data-testid={`payer-option-${m.id}`}
                          style={{ display: 'flex', gap: '10px', alignItems: 'center', padding: '10px 12px', cursor: 'pointer', borderBottom: '1px solid #f3f4f6', transition: 'background 0.15s' }}
                          onMouseEnter={e => e.currentTarget.style.background = '#f0fdf4'}
                          onMouseLeave={e => e.currentTarget.style.background = 'white'}>
                          <div style={{ width: '30px', height: '30px', borderRadius: '50%', background: '#0c3c60', color: 'white', display: 'flex', alignItems: 'center', justifyContent: 'center', fontWeight: 700, fontSize: '11px', flexShrink: 0 }}>{m.name?.charAt(0)}</div>
                          <div style={{ flex: 1, minWidth: 0 }}>
                            <div style={{ fontWeight: 600, fontSize: '13px', color: '#111827' }}>{m.prefix ? `${m.prefix} ` : ''}{m.name}</div>
                            <div style={{ fontSize: '11px', color: '#9ca3af', display: 'flex', gap: '6px', flexWrap: 'wrap' }}>
                              <span>{m.email}</span>
                              {m.membership_id && <span style={{ color: '#0c3c60', fontWeight: 600, fontFamily: 'monospace' }}>{m.membership_id}</span>}
                            </div>
                          </div>
                          <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'flex-end', gap: '2px' }}>
                            <span style={{ fontSize: '11px', textTransform: 'capitalize', fontWeight: 600, color: '#6b7280' }}>{m.membership_type}</span>
                            <span style={{ fontSize: '10px', color: m.status === 'approved' ? '#1e7a4d' : '#d97706' }}>{m.status}</span>
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </div>

            {/* Payer details (editable) */}
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '10px' }}>
              <div className="form-group" style={{ margin: 0 }}><label className="form-label">Payer Name *</label>
                <input value={form.member_name} onChange={e => setForm({ ...form, member_name: e.target.value })} className="form-input" placeholder="Name" data-testid="add-payer-name" />
              </div>
              <div className="form-group" style={{ margin: 0 }}><label className="form-label">Email</label>
                <input type="email" value={form.member_email} onChange={e => setForm({ ...form, member_email: e.target.value })} className="form-input" placeholder="Email" />
              </div>
            </div>

            {/* Amount */}
            <div className="form-group" style={{ marginTop: '10px' }}>
              <label className="form-label">Currency</label><select className="form-select" value={form.currency || 'INR'} onChange={e=>setForm({...form,currency:e.target.value})}><option>INR</option><option>USD</option></select><label className="form-label">Amount *</label>
              <input type="number" value={form.amount} onChange={e => setForm({ ...form, amount: e.target.value })} className="form-input" placeholder="Enter amount" data-testid="add-amount" style={{ fontSize: '16px', fontWeight: 700 }} />
            </div>

            {/* Payment Method */}
            <div className="form-group">
              <label className="form-label">Payment Method</label>
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: '8px' }}>
                {[
                  { value: 'razorpay', label: 'Razorpay', icon: CreditCard, color: '#1e40af' },
                  { value: 'upi', label: 'UPI', icon: QrCode, color: '#1e7a4d' },
                  { value: 'bank_transfer', label: 'Bank', icon: Building2, color: '#92400e' },
                  { value: 'manual', label: 'Cash/Other', icon: IndianRupee, color: '#6b7280' },
                ].map(({ value, label, icon: Icon, color }) => (
                  <div key={value} onClick={() => setForm({ ...form, payment_method: value })} data-testid={`method-${value}`}
                    style={{
                      display: 'flex', flexDirection: 'column', alignItems: 'center', gap: '4px',
                      padding: '10px 6px', borderRadius: '8px', cursor: 'pointer', transition: 'all 0.2s',
                      border: form.payment_method === value ? `2px solid ${color}` : '2px solid #e5e7eb',
                      background: form.payment_method === value ? `${color}10` : 'white',
                    }}>
                    <Icon size={18} style={{ color: form.payment_method === value ? color : '#9ca3af' }} />
                    <span style={{ fontSize: '11px', fontWeight: 600, color: form.payment_method === value ? color : '#9ca3af' }}>{label}</span>
                  </div>
                ))}
              </div>
            </div>

            {/* UTR / Transaction Reference (for UPI, Bank Transfer) */}
            {(form.payment_method === 'upi' || form.payment_method === 'bank_transfer' || form.payment_method === 'razorpay') && (
              <div className="form-group">
                <label className="form-label">{form.payment_method === 'razorpay' ? 'Razorpay Payment ID' : 'UTR / Transaction Reference'}</label>
                <input value={form.utr_number} onChange={e => setForm({ ...form, utr_number: e.target.value })} className="form-input"
                  placeholder={form.payment_method === 'razorpay' ? 'pay_xxxxx' : 'Enter UTR number'} data-testid="add-utr" />
              </div>
            )}

            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '10px' }}>
              <div className="form-group" style={{ margin: 0 }}>
                <label className="form-label">Purpose</label>
                <select value={form.purpose} onChange={e => setForm({ ...form, purpose: e.target.value })} className="form-select">
                  <option value="membership">Membership</option>
                  <option value="event_registration">Event Registration</option>
                </select>
              </div>
              <div className="form-group" style={{ margin: 0 }}>
                <label className="form-label">Membership Type</label>
                {form.purpose==='event_registration' && <label>Event registration ID<input className="form-input" value={form.event_registration_id || ''} onChange={e=>setForm({...form,event_registration_id:e.target.value})}/></label>}
                <select value={form.membership_type} onChange={e => setForm({ ...form, membership_type: e.target.value })} className="form-select">
                  {planOptions(form.membership_type).map(p => <option key={p.value} value={p.value}>{p.label}</option>)}
                </select>
              </div>
            </div>
            <div className="form-group"><label className="form-label">Notes (Optional)</label><textarea value={form.notes} onChange={e => setForm({ ...form, notes: e.target.value })} className="form-textarea" rows={2} placeholder="Payment notes..." /></div>
            <div style={{ display: 'flex', gap: '10px', justifyContent: 'flex-end', marginTop: '16px' }}>
              <button onClick={() => { setShowAddModal(false); setPayerSelected(false); setPayerSearch(''); setPayerResults([]); }} className="btn-secondary">Cancel</button>
              <button onClick={handleAdd} className="btn-primary" data-testid="save-payment-btn">Save Payment</button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
