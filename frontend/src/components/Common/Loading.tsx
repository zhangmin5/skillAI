import { Spin } from 'antd'
import { LoadingOutlined } from '@ant-design/icons'

interface Props {
  tip?: string
  fullscreen?: boolean
}

export default function Loading({ tip = '加载中...', fullscreen = false }: Props) {
  const indicator = <LoadingOutlined style={{ fontSize: 32 }} spin />

  if (fullscreen) {
    return (
      <div style={{
        display: 'flex', alignItems: 'center', justifyContent: 'center',
        height: '100vh', background: '#fff',
      }}>
        <Spin indicator={indicator} tip={tip} size="large">
          <div style={{ padding: 50 }} />
        </Spin>
      </div>
    )
  }

  return (
    <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', padding: 80 }}>
      <Spin indicator={indicator} tip={tip} size="large">
        <div style={{ padding: 50 }} />
      </Spin>
    </div>
  )
}
