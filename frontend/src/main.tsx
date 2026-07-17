import React from 'react'
import ReactDOM from 'react-dom/client'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { App as AntdApp, ConfigProvider } from 'antd'
import zhCN from 'antd/locale/zh_CN'
import App from './App'
import './styles.css'

const queryClient = new QueryClient({
  defaultOptions: {
    queries: { staleTime: 30_000, retry: 1, refetchOnWindowFocus: false },
  },
})

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <ConfigProvider
      locale={zhCN}
      theme={{
        token: {
          colorPrimary: '#93aa91',
          colorBgBase: '#fbfcfa',
          colorText: '#3f4d45',
          colorTextSecondary: '#7d8981',
          colorBorder: '#e4eae2',
          colorFillAlter: '#f5f8f3',
          borderRadius: 8,
          fontFamily: 'Inter, "PingFang SC", "Microsoft YaHei", sans-serif',
        },
        components: {
          Layout: { siderBg: '#fffdfa', bodyBg: '#f7f9f5', headerBg: '#fffdfa' },
          Menu: { itemBg: 'transparent', itemSelectedBg: '#edf4e9', itemSelectedColor: '#647e65', itemHoverBg: '#f3f7ef' },
          Table: { headerBg: '#f5f8f3', rowHoverBg: '#fafcf8', borderColor: '#e7ece5' },
          Button: { defaultBg: '#fffefa', defaultBorderColor: '#dfe7dc' },
        },
      }}
    >
      <AntdApp>
        <QueryClientProvider client={queryClient}>
          <App />
        </QueryClientProvider>
      </AntdApp>
    </ConfigProvider>
  </React.StrictMode>,
)
