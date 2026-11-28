/**
 * TanStack Query hooks — one place per endpoint.
 *
 * Mutations invalidate the queries they affect, which is what makes a status
 * change appear on the list and the dashboard without a manual refresh.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from './client';
import type {
  DashboardSummary,
  DueFollowUps,
  Enquiry,
  EnquiryEvent,
  EnquiryListRow,
  FollowUp,
  Lookups,
  Page,
  PriceItem,
  Quotation,
  RoutingSuggestion,
  SiteReport,
  SiteTask,
  TaskEvent,
  UserSummary,
} from './types';

export const keys = {
  lookups: ['lookups'] as const,
  enquiries: (params: Record<string, unknown>) => ['enquiries', params] as const,
  enquiry: (id: number | string) => ['enquiry', String(id)] as const,
  enquiryEvents: (id: number | string) => ['enquiry', String(id), 'events'] as const,
  routing: (id: number | string) => ['enquiry', String(id), 'routing'] as const,
  tasks: (params: Record<string, unknown>) => ['tasks', params] as const,
  task: (id: number | string) => ['task', String(id)] as const,
  report: (id: number | string) => ['report', String(id)] as const,
  quotation: (id: number | string) => ['quotation', String(id)] as const,
  quotations: (params: Record<string, unknown>) => ['quotations', params] as const,
  prices: ['price-master'] as const,
  dashboard: (params: Record<string, unknown>) => ['dashboard', params] as const,
  due: (params: Record<string, unknown>) => ['followups-due', params] as const,
  assignable: ['assignable-users'] as const,
};

/** Fetched once per session: nine channels change a few times a year. */
export function useLookups() {
  return useQuery({
    queryKey: keys.lookups,
    queryFn: async () => (await api.get<Lookups>('/lookups/')).data,
    staleTime: 60 * 60 * 1000,
  });
}

export function useEnquiries(params: Record<string, unknown>) {
  return useQuery({
    queryKey: keys.enquiries(params),
    queryFn: async () => (await api.get<Page<EnquiryListRow>>('/enquiries/', { params })).data,
    placeholderData: (previous) => previous,
  });
}

export function useEnquiry(id: number | string | undefined) {
  return useQuery({
    queryKey: keys.enquiry(id ?? 0),
    queryFn: async () => (await api.get<Enquiry>(`/enquiries/${id}/`)).data,
    enabled: Boolean(id),
  });
}

export function useEnquiryEvents(id: number | string | undefined) {
  return useQuery({
    queryKey: keys.enquiryEvents(id ?? 0),
    queryFn: async () => (await api.get<EnquiryEvent[]>(`/enquiries/${id}/events/`)).data,
    enabled: Boolean(id),
  });
}

export function useRoutingSuggestion(id: number | string | undefined, enabled: boolean) {
  return useQuery({
    queryKey: keys.routing(id ?? 0),
    queryFn: async () => (await api.get<RoutingSuggestion>(`/enquiries/${id}/routing/`)).data,
    enabled: Boolean(id) && enabled,
  });
}

/** Invalidate everything an enquiry mutation can touch. */
function useEnquiryInvalidation(id?: number | string) {
  const client = useQueryClient();
  return () => {
    client.invalidateQueries({ queryKey: ['enquiries'] });
    client.invalidateQueries({ queryKey: ['dashboard'] });
    client.invalidateQueries({ queryKey: ['followups-due'] });
    client.invalidateQueries({ queryKey: ['tasks'] });
    if (id !== undefined) {
      client.invalidateQueries({ queryKey: keys.enquiry(id) });
      client.invalidateQueries({ queryKey: keys.enquiryEvents(id) });
      client.invalidateQueries({ queryKey: keys.routing(id) });
    }
  };
}

export function useCreateEnquiry() {
  const invalidate = useEnquiryInvalidation();
  return useMutation({
    mutationFn: async (body: unknown) => (await api.post<Enquiry>('/enquiries/', body)).data,
    onSuccess: invalidate,
  });
}

export function useEnquiryAction(id: number | string, action: string) {
  const invalidate = useEnquiryInvalidation(id);
  return useMutation({
    mutationFn: async (body?: unknown) =>
      (await api.post<Enquiry>(`/enquiries/${id}/${action}/`, body ?? {})).data,
    onSuccess: invalidate,
  });
}

export function useTasks(params: Record<string, unknown>) {
  return useQuery({
    queryKey: keys.tasks(params),
    queryFn: async () => (await api.get<Page<SiteTask>>('/tasks/', { params })).data,
  });
}

export function useTaskEvents(id: number | string | undefined) {
  return useQuery({
    queryKey: [...keys.task(id ?? 0), 'events'],
    queryFn: async () => (await api.get<TaskEvent[]>(`/tasks/${id}/events/`)).data,
    enabled: Boolean(id),
  });
}

export function useAssignTask() {
  const invalidate = useEnquiryInvalidation();
  return useMutation({
    mutationFn: async (body: unknown) => (await api.post<SiteTask>('/tasks/', body)).data,
    onSuccess: invalidate,
  });
}

export function useStartTask() {
  const invalidate = useEnquiryInvalidation();
  return useMutation({
    mutationFn: async (taskId: number) => (await api.post<SiteTask>(`/tasks/${taskId}/start/`)).data,
    onSuccess: invalidate,
  });
}

export function useSiteReport(id: number | string | undefined) {
  return useQuery({
    queryKey: keys.report(id ?? 0),
    queryFn: async () => (await api.get<SiteReport>(`/site-reports/${id}/`)).data,
    enabled: Boolean(id),
  });
}

export function useCreateSiteReport() {
  const invalidate = useEnquiryInvalidation();
  return useMutation({
    mutationFn: async (body: unknown) => (await api.post<SiteReport>('/site-reports/', body)).data,
    onSuccess: invalidate,
  });
}

export function useReportAction(id: number | string, action: 'submit' | 'approve' | 'reject') {
  const client = useQueryClient();
  const invalidate = useEnquiryInvalidation();
  return useMutation({
    mutationFn: async (body?: unknown) =>
      (await api.post<SiteReport>(`/site-reports/${id}/${action}/`, body ?? {})).data,
    onSuccess: () => {
      invalidate();
      client.invalidateQueries({ queryKey: keys.report(id) });
    },
  });
}

export function usePriceMaster() {
  return useQuery({
    queryKey: keys.prices,
    queryFn: async () => (await api.get<PriceItem[]>('/price-master/')).data,
    staleTime: 10 * 60 * 1000,
  });
}

export function useQuotation(id: number | string | undefined) {
  return useQuery({
    queryKey: keys.quotation(id ?? 0),
    queryFn: async () => (await api.get<Quotation>(`/quotations/${id}/`)).data,
    enabled: Boolean(id),
  });
}

export function useQuotations(params: Record<string, unknown>) {
  return useQuery({
    queryKey: keys.quotations(params),
    queryFn: async () => (await api.get<Page<Quotation>>('/quotations/', { params })).data,
  });
}

export function useCreateQuotation(enquiryId: number | string) {
  const invalidate = useEnquiryInvalidation(enquiryId);
  return useMutation({
    mutationFn: async (body: unknown) =>
      (await api.post<Quotation>(`/enquiries/${enquiryId}/quotations/`, body)).data,
    onSuccess: invalidate,
  });
}

export function useSendQuotation(id: number | string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async () => (await api.post<Quotation>(`/quotations/${id}/send/`)).data,
    onSuccess: () => {
      client.invalidateQueries({ queryKey: keys.quotation(id) });
      client.invalidateQueries({ queryKey: ['enquiry'] });
      client.invalidateQueries({ queryKey: ['quotations'] });
    },
  });
}

export function useDashboard(params: Record<string, unknown>) {
  return useQuery({
    queryKey: keys.dashboard(params),
    queryFn: async () => (await api.get<DashboardSummary>('/dashboard/summary/', { params })).data,
  });
}

export function useDueFollowUps(params: Record<string, unknown>) {
  return useQuery({
    queryKey: keys.due(params),
    queryFn: async () => (await api.get<DueFollowUps>('/followups/due/', { params })).data,
  });
}

export function useLogFollowUp(enquiryId: number | string) {
  const invalidate = useEnquiryInvalidation(enquiryId);
  return useMutation({
    mutationFn: async (body: unknown) =>
      (await api.post<FollowUp>(`/enquiries/${enquiryId}/followups/`, body)).data,
    onSuccess: invalidate,
  });
}

/** Technicians (and team leaders), for the assign-a-visit dropdown. */
export function useAssignableUsers(role: 'TECHNICIAN' | 'TEAM_LEADER', enabled = true) {
  return useQuery({
    queryKey: [...keys.assignable, role],
    queryFn: async () =>
      (await api.get<UserSummary[]>('/users/', { params: { role } })).data,
    enabled,
    staleTime: 10 * 60 * 1000,
  });
}
