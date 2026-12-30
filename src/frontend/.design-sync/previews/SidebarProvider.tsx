// SidebarProvider is a required context wrapper - Sidebar, SidebarMenuButton,
// etc. all call useSidebar() internally and throw without it. This is the
// "main" full sidebar composition (realistic Somethink nav) - duplicated
// inline (not re-exported) into the other Sidebar-family preview files per
// the project's esbuild-pure-re-export gotcha.
import {
  SidebarProvider,
  Sidebar,
  SidebarHeader,
  SidebarContent,
  SidebarFooter,
  SidebarGroup,
  SidebarGroupLabel,
  SidebarGroupContent,
  SidebarMenu,
  SidebarMenuItem,
  SidebarMenuButton,
  Avatar,
  AvatarFallback,
} from 'somethink-ui';
import { Home, FileText, Upload, Settings } from 'lucide-react';

export function Default() {
  return (
    <SidebarProvider>
      <Sidebar
        collapsible="none"
        style={{ width: 260, borderRight: '1px solid var(--sidebar-border)' }}
      >
        <SidebarHeader>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, padding: '4px 8px' }}>
            <div
              style={{
                width: 28,
                height: 28,
                borderRadius: 8,
                background: 'var(--sidebar-primary)',
                color: 'var(--sidebar-primary-foreground)',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                fontWeight: 700,
                fontSize: 14,
              }}
            >
              S
            </div>
            <span style={{ fontWeight: 600, fontSize: 14 }}>Somethink</span>
          </div>
        </SidebarHeader>
        <SidebarContent>
          <SidebarGroup>
            <SidebarGroupLabel>Điều hướng</SidebarGroupLabel>
            <SidebarGroupContent>
              <SidebarMenu>
                <SidebarMenuItem>
                  <SidebarMenuButton isActive>
                    <Home />
                    <span>Trang chủ</span>
                  </SidebarMenuButton>
                </SidebarMenuItem>
                <SidebarMenuItem>
                  <SidebarMenuButton>
                    <FileText />
                    <span>Tài liệu của tôi</span>
                  </SidebarMenuButton>
                </SidebarMenuItem>
                <SidebarMenuItem>
                  <SidebarMenuButton>
                    <Upload />
                    <span>Đóng góp</span>
                  </SidebarMenuButton>
                </SidebarMenuItem>
                <SidebarMenuItem>
                  <SidebarMenuButton>
                    <Settings />
                    <span>Cài đặt</span>
                  </SidebarMenuButton>
                </SidebarMenuItem>
              </SidebarMenu>
            </SidebarGroupContent>
          </SidebarGroup>
        </SidebarContent>
        <SidebarFooter>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, padding: '4px 8px' }}>
            <Avatar>
              <AvatarFallback>NV</AvatarFallback>
            </Avatar>
            <div style={{ display: 'flex', flexDirection: 'column' }}>
              <span style={{ fontSize: 13, fontWeight: 500 }}>Nguyễn Văn A</span>
              <span style={{ fontSize: 11, opacity: 0.7 }}>Sinh viên</span>
            </div>
          </div>
        </SidebarFooter>
      </Sidebar>
    </SidebarProvider>
  );
}
