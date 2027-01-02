import { History, PaginationResponse, PowerPiApi } from "@powerpi/common-api";
import { InfiniteData, QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { renderHook, waitFor } from "@testing-library/react";
import { PropsWithChildren, Suspense } from "react";
import { vi } from "vitest";
import useInfiniteQueryHistory, { historyLoader } from "./useInfiniteQueryHistory";

const mocks = vi.hoisted(() => ({
    api: {
        getHistory: vi.fn(),
    },
}));

vi.mock("./useAPI", () => ({ default: () => mocks.api }));

const Wrapper = ({ children }: PropsWithChildren<unknown>) => {
    const queryClient = new QueryClient();
    return (
        <QueryClientProvider client={queryClient}>
            <Suspense>{children}</Suspense>
        </QueryClientProvider>
    );
};

const data: PaginationResponse<History> = {
    data: [
        {
            type: "type",
            entity: "entity",
            action: "action",
            timestamp: new Date().toISOString(),
            message: { key: "value" },
        },
    ],
    records: 1,
};

describe("historyLoader", () => {
    test("works", async () => {
        mocks.api.getHistory.mockImplementation(async () => data);

        const loader = historyLoader(
            new QueryClient(),
            mocks.api as unknown as PowerPiApi,
            undefined,
        );

        const result = (await loader()).data;
        const page = (result as InfiniteData<PaginationResponse<History>>).pages[0];
        expect(page).toBe(data);
    });
});

describe("useInfiniteQueryHistory", () => {
    test("works", async () => {
        mocks.api.getHistory.mockImplementation(async () => data);

        const { result } = renderHook(
            () => useInfiniteQueryHistory(undefined, undefined, undefined, undefined),
            {
                wrapper: Wrapper,
            },
        );

        await waitFor(() => expect(result.current?.data.pages[0]).toBe(data));
    });
});

describe("history pagination", () => {
    test("stops when a page has no records", async () => {
        mocks.api.getHistory.mockReset();
        mocks.api.getHistory.mockResolvedValue({ data: [], records: 0 });

        const { result } = renderHook(
            () => useInfiniteQueryHistory(undefined, undefined, undefined, undefined),
            { wrapper: Wrapper },
        );

        await waitFor(() => expect(result.current?.data.pages).toHaveLength(1));
        expect(result.current.hasNextPage).toBe(false);
    });

    test("continues from the oldest timestamp", async () => {
        mocks.api.getHistory.mockReset();
        const older = "2025-01-01T00:00:00.000Z";
        mocks.api.getHistory.mockResolvedValue({
            data: [data.data[0], { ...data.data[0], timestamp: older }],
            records: 2,
        });

        const { result } = renderHook(
            () => useInfiniteQueryHistory(undefined, undefined, undefined, undefined),
            { wrapper: Wrapper },
        );

        await waitFor(() => expect(result.current?.data.pages).toHaveLength(1));
        expect(result.current.hasNextPage).toBe(true);
        await result.current.fetchNextPage();
        expect(mocks.api.getHistory).toHaveBeenLastCalledWith(
            undefined,
            undefined,
            undefined,
            undefined,
            new Date(older),
            50,
        );
    });
});
