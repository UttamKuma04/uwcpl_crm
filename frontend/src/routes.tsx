/**
 * Route table.
 *
 * Every screen sits behind RequireAuth, and the role-restricted ones behind
 * RequireMenu, which reads the menu list the server returned. Lazy-loaded per
 * route, so a technician never downloads the quotation module.
 */
import { lazy, Suspense } from 'react';
import { Navigate, Route, Routes } from 'react-router-dom';
import { Layout } from '@/components/Layout';
import { Spinner } from '@/components/ui';
import { RequireAuth, RequireMenu, useHomePath } from '@/auth/RequireAuth';
import { LoginPage } from '@/features/auth/LoginPage';

const DashboardPage = lazy(() =>
  import('@/features/dashboard/DashboardPage').then((m) => ({ default: m.DashboardPage })),
);
const EnquiryListPage = lazy(() =>
  import('@/features/enquiries/EnquiryListPage').then((m) => ({ default: m.EnquiryListPage })),
);
const EnquiryCreatePage = lazy(() =>
  import('@/features/enquiries/EnquiryCreatePage').then((m) => ({
    default: m.EnquiryCreatePage,
  })),
);
const EnquiryDetailPage = lazy(() =>
  import('@/features/enquiries/EnquiryDetailPage').then((m) => ({
    default: m.EnquiryDetailPage,
  })),
);
const TaskListPage = lazy(() =>
  import('@/features/tasks/TaskListPage').then((m) => ({ default: m.TaskListPage })),
);
const ReportReviewPage = lazy(() =>
  import('@/features/tasks/ReportReviewPage').then((m) => ({ default: m.ReportReviewPage })),
);
const QuotationListPage = lazy(() =>
  import('@/features/quotations/QuotationPages').then((m) => ({
    default: m.QuotationListPage,
  })),
);
const QuotationDetailPage = lazy(() =>
  import('@/features/quotations/QuotationPages').then((m) => ({
    default: m.QuotationDetailPage,
  })),
);
const FollowUpsPage = lazy(() =>
  import('@/features/followups/FollowUpsPage').then((m) => ({ default: m.FollowUpsPage })),
);
const PriceMasterPage = lazy(() =>
  import('@/features/pricemaster/PriceMasterPage').then((m) => ({
    default: m.PriceMasterPage,
  })),
);

/** Land each role on the first screen its own menu list offers. */
function Home() {
  return <Navigate to={useHomePath()} replace />;
}

export function AppRoutes() {
  return (
    <Suspense fallback={<Spinner />}>
      <Routes>
        <Route path="/login" element={<LoginPage />} />

        <Route element={<RequireAuth />}>
          <Route element={<Layout />}>
            <Route index element={<Home />} />

            <Route element={<RequireMenu menu="dashboard" />}>
              <Route path="dashboard" element={<DashboardPage />} />
            </Route>

            <Route element={<RequireMenu menu="enquiries" />}>
              <Route path="enquiries" element={<EnquiryListPage />} />
              <Route path="enquiries/new" element={<EnquiryCreatePage />} />
              <Route path="enquiries/:id" element={<EnquiryDetailPage />} />
            </Route>

            <Route element={<RequireMenu menu="tasks" />}>
              <Route path="tasks" element={<TaskListPage />} />
              <Route path="site-reports/:id" element={<ReportReviewPage />} />
            </Route>

            <Route element={<RequireMenu menu="quotations" />}>
              <Route path="quotations" element={<QuotationListPage />} />
              <Route path="quotations/:id" element={<QuotationDetailPage />} />
            </Route>

            <Route element={<RequireMenu menu="followups" />}>
              <Route path="followups" element={<FollowUpsPage />} />
            </Route>

            <Route element={<RequireMenu menu="price-master" />}>
              <Route path="price-master" element={<PriceMasterPage />} />
            </Route>

            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        </Route>
      </Routes>
    </Suspense>
  );
}
