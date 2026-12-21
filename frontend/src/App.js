import React from 'react';
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { HelmetProvider } from 'react-helmet-async';
import { AuthProvider, useAuth } from './contexts/AuthContext';
import './App.css';

import HomePage from './pages/public/HomePage';
import AboutPage from './pages/public/AboutPage';
import MembersPage from './pages/public/MembersPage';
import EventsPage from './pages/public/EventsPage';
import JournalPage from './pages/public/JournalPage';
import JournalGuidelinesPage from './pages/public/JournalGuidelinesPage';
import EditorialBoardPage from './pages/public/EditorialBoardPage';
import GalleryPage from './pages/public/GalleryPage';
import ContactPage from './pages/public/ContactPage';
import MembershipApplyPage from './pages/public/MembershipApplyPage';
import EventRegistrationPage from './pages/public/EventRegistrationPage';
import ECMembersPage from './pages/public/ECMembersPage';
import EventDetailPage from './pages/public/EventDetailPage';
import CertificateVerifyPage from './pages/public/CertificateVerifyPage';
import MembershipUpgradePage from './pages/public/MembershipUpgradePage';
import CustomScripts from './components/CustomScripts';

import LoginPage from './pages/admin/LoginPage';
import AdminLayout from './components/admin/AdminLayout';
import DashboardPage from './pages/admin/DashboardPage';
import MembersAdmin from './pages/admin/MembersAdmin';
import PaymentsAdmin from './pages/admin/PaymentsAdmin';
import EventsAdmin from './pages/admin/EventsAdmin';
import ConferenceDashboard from './pages/admin/ConferenceDashboard';
import NewsAdmin from './pages/admin/NewsAdmin';
import AnnouncementsPage from './pages/public/AnnouncementsPage';
import AnnouncementDetailPage from './pages/public/AnnouncementDetailPage';
import GalleryAdmin from './pages/admin/GalleryAdmin';
import PublicationsAdmin from './pages/admin/PublicationsAdmin';
import EmailAdmin from './pages/admin/EmailAdmin';
import EmailTemplatesAdmin from './pages/admin/EmailTemplatesAdmin';
import ExecutiveAdmin from './pages/admin/ExecutiveAdmin';
import CertificatesAdmin from './pages/admin/CertificatesAdmin';
import ReportsAdmin from './pages/admin/ReportsAdmin';
import CMSAdmin from './pages/admin/CMSAdmin';
import RolesAdmin from './pages/admin/RolesAdmin';
import SliderAdmin from './pages/admin/SliderAdmin';
import EventRegistrations from './pages/admin/EventRegistrations';
import DelegateProfile from './pages/admin/DelegateProfile';
import EventOffers from './pages/admin/EventOffers';
import PaymentSettings from './pages/admin/PaymentSettings';
import WhatsappAdmin from './pages/admin/WhatsappAdmin';
import WhatsappTemplatesAdmin from './pages/admin/WhatsappTemplatesAdmin';
import MembershipAdmin from './pages/admin/MembershipAdmin';
import CertificateDesigner from './pages/admin/CertificateDesigner';
import EventDetailEditor from './pages/admin/EventDetailEditor';
import BackupAdmin from './pages/admin/BackupAdmin';
import JournalAdmin from './pages/admin/JournalAdmin';
import SponsorsAdmin from './pages/admin/SponsorsAdmin';
import PopupAdmin from './pages/admin/PopupAdmin';
import ArchiveAdmin from './pages/admin/ArchiveAdmin';
import ArchivePage from './pages/public/ArchivePage';
import ScrollToTop from './components/ScrollToTop';

const ProtectedRoute = ({ children }) => {
  const { admin } = useAuth();
  if (!admin) return <Navigate to="/admin/login" replace />;
  if (admin.role === "conference_staff" && !/^\/admin\/events(?:\/[^/]+\/(?:dashboard|preview|registrations|delegates\/[^/]+))?\/?$/.test(window.location.pathname)) return <Navigate to="/admin/events" replace />;
  return children;
};

function App() {
  return (
    <HelmetProvider>
    <AuthProvider>
      <BrowserRouter>
        <ScrollToTop />
        <CustomScripts />
        <Routes>
          <Route path="/" element={<HomePage />} />
          <Route path="/about" element={<AboutPage />} />
          <Route path="/archive" element={<ArchivePage />} />
          <Route path="/members" element={<MembersPage />} />
          <Route path="/events" element={<EventsPage />} />
          <Route path="/journal" element={<JournalPage />} />
          <Route path="/journal/editorial-board" element={<EditorialBoardPage />} />
          <Route path="/journal/guidelines" element={<JournalGuidelinesPage />} />
          <Route path="/publications" element={<JournalPage />} />
          <Route path="/gallery" element={<GalleryPage />} />
          <Route path="/announcements" element={<AnnouncementsPage />} />
          <Route path="/announcements/:newsId" element={<AnnouncementDetailPage />} />
          <Route path="/contact" element={<ContactPage />} />
          <Route path="/apply" element={<MembershipApplyPage />} />
          <Route path="/ec-members" element={<ECMembersPage />} />
          <Route path="/events/:eventId" element={<EventDetailPage />} />
          <Route path="/verify" element={<CertificateVerifyPage />} />
          <Route path="/upgrade" element={<MembershipUpgradePage />} />
          <Route path="/events/:eventId/register" element={<EventRegistrationPage />} />
          <Route path="/admin/login" element={<LoginPage />} />
          <Route path="/admin" element={<ProtectedRoute><AdminLayout /></ProtectedRoute>}>
            <Route index element={<Navigate to="dashboard" replace />} />
            <Route path="dashboard" element={<DashboardPage />} />
            <Route path="members" element={<MembersAdmin />} />
            <Route path="payments" element={<PaymentsAdmin />} />
            <Route path="events" element={<EventsAdmin />} />
            <Route path="events/:eventId/dashboard" element={<ConferenceDashboard />} />
            <Route path="events/:eventId/preview" element={<EventDetailPage preview />} />
            <Route path="events/:eventId/registrations" element={<EventRegistrations />} />
            <Route path="events/:eventId/delegates/:regId" element={<DelegateProfile />} />
            <Route path="events/:eventId/offers" element={<EventOffers />} />
            <Route path="events/:eventId/details" element={<EventDetailEditor />} />
            <Route path="news" element={<NewsAdmin />} />
            <Route path="gallery" element={<GalleryAdmin />} />
            <Route path="publications" element={<PublicationsAdmin />} />
            <Route path="email" element={<EmailAdmin />} />
            <Route path="email-templates" element={<EmailTemplatesAdmin />} />
            <Route path="executive" element={<ExecutiveAdmin />} />
            <Route path="certificates" element={<CertificatesAdmin />} />
            <Route path="certificates/design/:id" element={<CertificateDesigner />} />
            <Route path="reports" element={<ReportsAdmin />} />
            <Route path="cms" element={<CMSAdmin />} />
            <Route path="sliders" element={<SliderAdmin />} />
            <Route path="payment-settings" element={<PaymentSettings />} />
            <Route path="whatsapp" element={<WhatsappAdmin />} />
            <Route path="whatsapp-templates" element={<WhatsappTemplatesAdmin />} />
            <Route path="membership-plans" element={<MembershipAdmin />} />
            <Route path="backup" element={<BackupAdmin />} />
            <Route path="journal" element={<JournalAdmin />} />
            <Route path="roles" element={<RolesAdmin />} />
            <Route path="sponsors" element={<SponsorsAdmin />} />
            <Route path="popup" element={<PopupAdmin />} />
            <Route path="archives" element={<ArchiveAdmin />} />
          </Route>
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
    </HelmetProvider>
  );
}

export default App;
