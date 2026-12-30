import { Tabs, TabsList, TabsTrigger, TabsContent } from 'somethink-ui';

export function Default() {
  return (
    <Tabs defaultValue="de-thi" style={{ width: 380 }}>
      <TabsList>
        <TabsTrigger value="de-thi">Đề thi</TabsTrigger>
        <TabsTrigger value="tai-lieu">Tài liệu</TabsTrigger>
        <TabsTrigger value="binh-luan">Bình luận</TabsTrigger>
      </TabsList>
      <TabsContent value="de-thi">
        <p style={{ fontSize: 14, color: 'var(--muted-foreground)' }}>
          12 đề thi Giải tích 1 được chia sẻ trong học kỳ này.
        </p>
      </TabsContent>
      <TabsContent value="tai-lieu">
        <p style={{ fontSize: 14, color: 'var(--muted-foreground)' }}>
          8 tài liệu ôn tập kèm slide bài giảng.
        </p>
      </TabsContent>
      <TabsContent value="binh-luan">
        <p style={{ fontSize: 14, color: 'var(--muted-foreground)' }}>
          Chưa có bình luận nào cho môn học này.
        </p>
      </TabsContent>
    </Tabs>
  );
}

export function SecondTabActive() {
  return (
    <Tabs defaultValue="tai-lieu" style={{ width: 380 }}>
      <TabsList>
        <TabsTrigger value="de-thi">Đề thi</TabsTrigger>
        <TabsTrigger value="tai-lieu">Tài liệu</TabsTrigger>
        <TabsTrigger value="binh-luan">Bình luận</TabsTrigger>
      </TabsList>
      <TabsContent value="de-thi">
        <p style={{ fontSize: 14, color: 'var(--muted-foreground)' }}>
          12 đề thi Giải tích 1 được chia sẻ trong học kỳ này.
        </p>
      </TabsContent>
      <TabsContent value="tai-lieu">
        <p style={{ fontSize: 14, color: 'var(--muted-foreground)' }}>
          8 tài liệu ôn tập kèm slide bài giảng.
        </p>
      </TabsContent>
      <TabsContent value="binh-luan">
        <p style={{ fontSize: 14, color: 'var(--muted-foreground)' }}>
          Chưa có bình luận nào cho môn học này.
        </p>
      </TabsContent>
    </Tabs>
  );
}

export function WithDisabledTab() {
  return (
    <Tabs defaultValue="de-thi" style={{ width: 380 }}>
      <TabsList>
        <TabsTrigger value="de-thi">Đề thi</TabsTrigger>
        <TabsTrigger value="tai-lieu" disabled>
          Tài liệu
        </TabsTrigger>
        <TabsTrigger value="binh-luan">Bình luận</TabsTrigger>
      </TabsList>
      <TabsContent value="de-thi">
        <p style={{ fontSize: 14, color: 'var(--muted-foreground)' }}>
          12 đề thi Giải tích 1 được chia sẻ trong học kỳ này.
        </p>
      </TabsContent>
      <TabsContent value="tai-lieu">
        <p style={{ fontSize: 14, color: 'var(--muted-foreground)' }}>
          8 tài liệu ôn tập kèm slide bài giảng.
        </p>
      </TabsContent>
      <TabsContent value="binh-luan">
        <p style={{ fontSize: 14, color: 'var(--muted-foreground)' }}>
          Chưa có bình luận nào cho môn học này.
        </p>
      </TabsContent>
    </Tabs>
  );
}
