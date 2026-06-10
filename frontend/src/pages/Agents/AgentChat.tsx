import { useEffect, useState, useRef } from 'react'
import { Typography, Input, Button, Space, Drawer, List, Avatar, Tag, Spin, Empty } from 'antd'
import {
  SendOutlined,
  RobotOutlined,
  UserOutlined,
  ToolOutlined,
  HistoryOutlined,
  LoadingOutlined,
} from '@ant-design/icons'
import { useParams } from 'react-router-dom'
import { agentApi } from '../../api/client'

const { Title, Text, Paragraph } = Typography
const { TextArea } = Input

interface ChatMessage {
  role: 'user' | 'assistant' | 'tool' | 'system'
  content: string
  toolName?: string
  toolArgs?: any
  timestamp: string
}

interface Conversation {
  id: string
  title: string | null
  created_at: string
}

interface Props {
  agentId?: string
  agentName?: string
  onClose?: () => void
}

export default function AgentChat({ agentId: propAgentId, agentName: propAgentName, onClose }: Props) {
  const { id: routeAgentId } = useParams<{ id: string }>()
  const agentId = propAgentId || routeAgentId || ''
  const agentName = propAgentName || 'Agent'
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [input, setInput] = useState('')
  const [sending, setSending] = useState(false)
  const [conversationId, setConversationId] = useState<string | undefined>()
  const [history, setHistory] = useState<Conversation[]>([])
  const [historyOpen, setHistoryOpen] = useState(false)
  const messagesEndRef = useRef<HTMLDivElement>(null)

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }

  useEffect(() => { scrollToBottom() }, [messages])

  useEffect(() => {
    agentApi.listConversations(agentId).then((res) => {
      setHistory(res.data.data || [])
    }).catch(() => {})
  }, [agentId])

  const sendMessage = async () => {
    if (!input.trim() || sending) return

    const userMsg: ChatMessage = {
      role: 'user',
      content: input.trim(),
      timestamp: new Date().toISOString(),
    }
    setMessages((prev) => [...prev, userMsg])
    setInput('')
    setSending(true)

    // Add a loading indicator
    setMessages((prev) => [...prev, {
      role: 'assistant',
      content: '__loading__',
      timestamp: new Date().toISOString(),
    }])

    try {
      // Try SSE streaming first
      const baseUrl = (await import('../../api/client')).default.defaults.baseURL || '/api/v1'
      const token = localStorage.getItem('access_token')
      const sseUrl = `${baseUrl}/agents/${agentId}/chat/stream`

      const sseResponse = await fetch(sseUrl, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'Authorization': `Bearer ${token}`,
        },
        body: JSON.stringify({
          message: userMsg.content,
          conversation_id: conversationId,
        }),
      })

      if (sseResponse.ok && sseResponse.body) {
        // SSE streaming path
        const reader = sseResponse.body.getReader()
        const decoder = new TextDecoder()
        let buffer = ''
        let assistantContent = ''

        // Remove loading, add streaming assistant message
        setMessages((prev) => {
          const withoutLoading = prev.filter((m) => m.content !== '__loading__')
          return [...withoutLoading, {
            role: 'assistant' as const,
            content: '',
            timestamp: new Date().toISOString(),
          }]
        })

        while (true) {
          const { done, value } = await reader.read()
          if (done) break

          buffer += decoder.decode(value, { stream: true })
          const lines = buffer.split('\n')
          buffer = lines.pop() || ''

          for (const line of lines) {
            if (!line.startsWith('data:')) continue
            const dataStr = line.slice(5).trim()
            if (!dataStr || dataStr === '[DONE]') continue

            try {
              const event = JSON.parse(dataStr)
              if (event.content) {
                assistantContent += event.content
                // Update the last assistant message with new content
                setMessages((prev) => {
                  const updated = [...prev]
                  const lastIdx = updated.length - 1
                  if (lastIdx >= 0 && updated[lastIdx].role === 'assistant') {
                    updated[lastIdx] = { ...updated[lastIdx], content: assistantContent }
                  }
                  return updated
                })
              }
              if (event.conversation_id) {
                setConversationId(event.conversation_id)
              }
            } catch { /* skip malformed JSON */ }
          }
        }

        // Finalize: if no content was streamed, show a fallback
        if (!assistantContent) {
          setMessages((prev) => {
            const updated = [...prev]
            const lastIdx = updated.length - 1
            if (lastIdx >= 0 && updated[lastIdx].role === 'assistant' && !updated[lastIdx].content) {
              updated[lastIdx] = { ...updated[lastIdx], content: '（未收到响应）' }
            }
            return updated
          })
        }
      } else {
        // Fallback to non-streaming
        const res = await agentApi.chat(agentId, {
          message: userMsg.content,
          conversation_id: conversationId,
        })
        const data = res.data.data
        if (data?.conversation_id) setConversationId(data.conversation_id)

        setMessages((prev) => {
          const withoutLoading = prev.filter((m) => m.content !== '__loading__')
          return [...withoutLoading, {
            role: 'assistant' as const,
            content: (data as any)?.reply || (data as any)?.content || '（无响应内容）',
            timestamp: new Date().toISOString(),
          }]
        })
      }
    } catch (err: any) {
      const errMsg = err?.response?.data?.detail || err?.message || '请求失败'
      setMessages((prev) => {
        const withoutLoading = prev.filter((m) => m.content !== '__loading__')
        return [...withoutLoading, {
          role: 'assistant' as const,
          content: `❌ 错误: ${errMsg}`,
          timestamp: new Date().toISOString(),
        }]
      })
    } finally {
      setSending(false)
    }
  }

  const loadConversation = async (convId: string) => {
    try {
      const res = await agentApi.getMessages(agentId, convId)
      const msgs = (res.data.data || []).map((m: any) => ({
        role: m.role,
        content: m.content || '',
        timestamp: m.created_at,
      }))
      setMessages(msgs)
      setConversationId(convId)
      setHistoryOpen(false)
    } catch { /* handled */ }
  }

  const startNewChat = () => {
    setMessages([])
    setConversationId(undefined)
  }

  const renderMessage = (msg: ChatMessage, idx: number) => {
    if (msg.content === '__loading__') {
      return (
        <div key={idx} style={{ display: 'flex', justifyContent: 'flex-start', marginBottom: 16 }}>
          <Avatar icon={<RobotOutlined />} style={{ backgroundColor: '#1677ff', flexShrink: 0 }} />
          <div style={{ marginLeft: 12, background: '#f5f5f5', borderRadius: 12, padding: '12px 16px', maxWidth: '70%' }}>
            <Spin indicator={<LoadingOutlined style={{ fontSize: 18 }} />} />
            <Text type="secondary" style={{ marginLeft: 8 }}>思考中...</Text>
          </div>
        </div>
      )
    }

    if (msg.role === 'user') {
      return (
        <div key={idx} style={{ display: 'flex', justifyContent: 'flex-end', marginBottom: 16 }}>
          <div style={{ background: '#1677ff', color: '#fff', borderRadius: 12, padding: '12px 16px', maxWidth: '70%' }}>
            <Paragraph style={{ margin: 0, color: '#fff', whiteSpace: 'pre-wrap' }}>{msg.content}</Paragraph>
          </div>
          <Avatar icon={<UserOutlined />} style={{ backgroundColor: '#87d068', marginLeft: 12, flexShrink: 0 }} />
        </div>
      )
    }

    if (msg.role === 'tool') {
      return (
        <div key={idx} style={{ display: 'flex', justifyContent: 'flex-start', marginBottom: 12 }}>
          <Avatar icon={<ToolOutlined />} size="small" style={{ backgroundColor: '#faad14', flexShrink: 0 }} />
          <div style={{ marginLeft: 12, background: '#fffbe6', border: '1px solid #ffe58f', borderRadius: 8, padding: '8px 12px', maxWidth: '65%', fontSize: 12 }}>
            <Tag color="orange" style={{ marginBottom: 4 }}>{msg.toolName}</Tag>
            <Paragraph style={{ margin: 0, fontSize: 12, color: '#666', whiteSpace: 'pre-wrap' }}>{msg.content}</Paragraph>
          </div>
        </div>
      )
    }

    // Assistant
    const isErr = msg.content.startsWith('❌')
    return (
      <div key={idx} style={{ display: 'flex', justifyContent: 'flex-start', marginBottom: 16 }}>
        <Avatar icon={<RobotOutlined />} style={{ backgroundColor: '#1677ff', flexShrink: 0 }} />
        <div style={{
          marginLeft: 12,
          background: isErr ? '#fff2f0' : '#f5f5f5',
          border: isErr ? '1px solid #ffccc7' : 'none',
          borderRadius: 12,
          padding: '12px 16px',
          maxWidth: '70%',
        }}>
          <Paragraph style={{ margin: 0, whiteSpace: 'pre-wrap', color: isErr ? '#cf1322' : undefined }}>
            {msg.content}
          </Paragraph>
        </div>
      </div>
    )
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: 'calc(100vh - 140px)' }}>
      {/* Header */}
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12 }}>
        <Space>
          <Avatar icon={<RobotOutlined />} style={{ backgroundColor: '#1677ff' }} />
          <Title level={5} style={{ margin: 0 }}>{agentName}</Title>
        </Space>
        <Space>
          {onClose && (
            <Button icon={<HistoryOutlined />} onClick={onClose}>返回</Button>
          )}
          <Button icon={<HistoryOutlined />} onClick={() => setHistoryOpen(true)}>历史</Button>
          <Button onClick={startNewChat}>新对话</Button>
        </Space>
      </div>

      {/* Messages */}
      <div style={{
        flex: 1, overflowY: 'auto', border: '1px solid #f0f0f0', borderRadius: 12,
        padding: 16, background: '#fafafa',
      }}>
        {messages.length === 0 && (
          <Empty style={{ marginTop: 100 }} description={
            <Space direction="vertical">
              <Text type="secondary">开始与 {agentName} 对话</Text>
              <Text type="secondary" style={{ fontSize: 12 }}>Agent 将使用 ReAct 引擎进行推理和工具调用</Text>
            </Space>
          }>
            <RobotOutlined style={{ fontSize: 48, color: '#1677ff' }} />
          </Empty>
        )}
        {messages.map((msg, idx) => renderMessage(msg, idx))}
        <div ref={messagesEndRef} />
      </div>

      {/* Input */}
      <div style={{ marginTop: 12 }}>
        <Space.Compact style={{ width: '100%' }}>
          <TextArea
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onPressEnter={(e) => {
              if (!e.shiftKey) { e.preventDefault(); sendMessage() }
            }}
            placeholder="输入消息... (Enter 发送, Shift+Enter 换行)"
            autoSize={{ minRows: 1, maxRows: 4 }}
            disabled={sending}
            style={{ borderRadius: '8px 0 0 8px' }}
          />
          <Button type="primary" icon={<SendOutlined />} onClick={sendMessage}
            loading={sending} style={{ height: 'auto', borderRadius: '0 8px 8px 0', width: 60 }}>
          </Button>
        </Space.Compact>
      </div>

      {/* History Drawer */}
      <Drawer title="对话历史" open={historyOpen} onClose={() => setHistoryOpen(false)} width={360}>
        <List
          dataSource={history}
          locale={{ emptyText: '暂无对话历史' }}
          renderItem={(conv) => (
            <List.Item
              style={{ cursor: 'pointer', borderRadius: 8, padding: '8px 12px' }}
              onClick={() => loadConversation(conv.id)}
            >
              <List.Item.Meta
                avatar={<Avatar icon={<RobotOutlined />} size="small" />}
                title={conv.title || '新对话'}
                description={conv.created_at?.slice(0, 16).replace('T', ' ')}
              />
            </List.Item>
          )}
        />
      </Drawer>
    </div>
  )
}
